import 'dart:async';
import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../utils/constants.dart';
import 'api_client.dart';

final webSocketClientProvider = Provider<WebSocketClient>((ref) {
  final client = WebSocketClient(
    // Inject a callback that returns the freshest access token — when Dio
    // rotates the JWT mid-session, reconnects use the new one instead of a
    // stale closure-captured value (the previous 403-storm bug).
    getCurrentToken: () => ref.read(apiClientProvider).cachedToken,
    // A refused socket is usually an expired access token while the app sat
    // idle (no request to trigger Dio's refresh): refresh it before retrying.
    refreshToken: () => ref.read(apiClientProvider).refreshSession(),
  );
  ref.onDispose(client.disconnect);
  return client;
});

class WebSocketClient {
  final String? Function()? _getCurrentToken;
  final Future<String?> Function()? _refreshToken;

  /// Opens the socket. Injectable so tests can script connection failures.
  final WebSocketChannel Function(Uri uri) _connectChannel;

  WebSocketClient({
    String? Function()? getCurrentToken,
    Future<String?> Function()? refreshToken,
    WebSocketChannel Function(Uri uri)? connectChannel,
  })  : _getCurrentToken = getCurrentToken,
        _refreshToken = refreshToken,
        _connectChannel = connectChannel ?? WebSocketChannel.connect;

  WebSocketChannel? _channel;
  StreamController<Map<String, dynamic>>? _controller;
  int? _connectedUserId;
  String? _connectedToken;
  Timer? _pingTimer;
  // Incremented on every disconnect/reconnect cycle so stale delayed callbacks
  // can detect they belong to an old generation and skip firing.
  int _generation = 0;
  // One per socket opened. A socket's callbacks act only while it is still the
  // current one, so a socket this client replaced (or one whose failure was
  // already reported by another callback) cannot schedule a reconnect.
  int _attempt = 0;
  // At most one reconnect is ever pending. A failed attempt reports itself up
  // to three times (`ready` fails, the stream errors, the stream closes); when
  // each of those scheduled its own retry, retries multiplied through an
  // outage and then kept closing each other's sockets after it.
  Timer? _reconnectTimer;
  // Refused attempts in a row, each counted once. A client left open with an
  // expired token retried every 5 s for as long as it stayed open — ~17,000
  // refused handshakes a day per idle phone, and no live updates (QA
  // 2026-12-16). Retries now back off, and refresh the token first.
  int _failures = 0;
  int _countedAttempt = 0;

  /// Returns a stream of WebSocket events for the given user.
  ///
  /// [token] is the user's current JWT access token — required by the backend
  /// to authenticate the connection and prevent cross-user subscription. It
  /// is appended as `?token=` because WebSocket handshakes can't carry
  /// custom Authorization headers in browsers.
  ///
  /// If already connected for this user, the existing broadcast stream is
  /// returned so multiple screens can subscribe without tearing down the
  /// connection or replacing the controller.
  Stream<Map<String, dynamic>> connect(int userId, String token) {
    if (_connectedUserId == userId &&
        _connectedToken == token &&
        _controller != null &&
        !_controller!.isClosed) {
      // Same user + same token — reuse the broadcast stream but if the
      // underlying channel is gone (killed while the phone was locked) kick
      // off an immediate reconnect instead of waiting for the delayed-timer
      // path.
      if (_channel == null) {
        _generation++;
        _connect(userId, token, _generation);
      }
      return _controller!.stream;
    }

    _connectedUserId = userId;
    _connectedToken = token;
    _generation++;
    _controller?.close();
    _controller = StreamController<Map<String, dynamic>>.broadcast();

    _connect(userId, token, _generation);
    return _controller!.stream;
  }

  /// Force a fresh socket for the current user. Call from lifecycle resume
  /// handlers — Android Doze can kill the underlying socket without firing
  /// onDone, so a stale `_channel` reference looks alive but isn't. This
  /// closes the old channel, bumps the generation (cancels stale retry
  /// timers), and opens a new one. The broadcast stream/controller is left
  /// alone so existing subscribers keep receiving events.
  void forceReconnect() {
    final userId = _connectedUserId;
    final token = _connectedToken;
    if (userId == null || token == null) return;
    _generation++;
    _pingTimer?.cancel();
    try {
      _channel?.sink.close();
    } catch (_) {}
    _channel = null;
    _connect(userId, _resolveReconnectToken(token), _generation);
  }

  /// Resolves the token to use for the *next* reconnect. Prefers the
  /// freshly-cached token from the API client (which Dio rotates on every
  /// successful refresh) over the closure-captured one. Falls back to the
  /// captured token if the callback is unavailable or returns null —
  /// preserves behavior for callers that don't inject a token resolver.
  String _resolveReconnectToken(String capturedToken) {
    try {
      final current = _getCurrentToken?.call();
      return (current != null && current.isNotEmpty) ? current : capturedToken;
    } catch (_) {
      // The resolver reads `apiClientProvider` off the Riverpod container. If
      // the container has been disposed — app shutting down, or a widget test
      // tearing down — that read throws `Bad state: Tried to read a provider
      // from a ProviderContainer that was already disposed`, which surfaces as
      // an uncaught async error rather than anything actionable. The reconnect
      // it belongs to is moot at that point, so fall back to the captured
      // token and let the generation guard drop the attempt.
      return capturedToken;
    }
  }

  /// Schedule a reconnect attempt, skipping it if this cycle is already stale.
  ///
  /// The generation check has to happen *here*, not inside `_connect`: the
  /// token argument is evaluated before the call, so resolving it first would
  /// touch a possibly-disposed container before `_connect` ever got the chance
  /// to bail out.
  void _scheduleReconnect(
      int userId, String capturedToken, int generation, Duration delay,
      {bool refreshFirst = false}) {
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(delay, () async {
      if (generation != _generation) return;
      if (refreshFirst && _refreshToken != null) {
        try {
          await _refreshToken();
        } catch (_) {}
        if (generation != _generation) return;
      }
      _connect(userId, _resolveReconnectToken(capturedToken), generation);
    });
  }

  /// A refused or failed attempt: wait 5 s, doubling to at most 2 min, and
  /// from the second failure in a row refresh the token before retrying.
  void _retryAfterFailure(int userId, String token, int generation, int attempt) {
    if (_countedAttempt != attempt) {
      _countedAttempt = attempt;
      _failures++;
    }
    final seconds = (5 * (1 << (_failures - 1).clamp(0, 5))).clamp(5, 120);
    _scheduleReconnect(userId, token, generation, Duration(seconds: seconds),
        refreshFirst: _failures >= 2);
  }

  void _connect(int userId, String token, int generation) {
    // Bail out if this callback belongs to a stale reconnect cycle.
    if (generation != _generation) return;

    // Cache the actually-used token on the instance so a same-token
    // connect() call short-circuits correctly.
    _connectedToken = token;

    // From here this is the current socket; anything still pending for an
    // earlier one is void.
    final attempt = ++_attempt;
    _reconnectTimer?.cancel();
    bool isCurrent() => generation == _generation && attempt == _attempt;

    try {
      // Close any existing channel before opening a new one.
      _channel?.sink.close();
      _channel = null;

      final uri = Uri.parse(
        '${AppConstants.wsBaseUrl}/$userId?token=${Uri.encodeQueryComponent(token)}',
      );
      _channel = _connectChannel(uri);
      var opened = false;
      _channel!.ready.then((_) {
        if (!isCurrent()) return;
        opened = true;
        _failures = 0;
      }, onError: (_) {});

      // Catch connection-level errors (e.g. DNS failure, TLS rejection,
      // auth failure — the backend closes with 1008 on bad/expired token).
      _channel!.ready.catchError((_) {
        if (!isCurrent()) return;
        _channel = null;
        _retryAfterFailure(userId, token, generation, attempt);
      });

      _channel!.stream.listen(
        (data) {
          if (data is String) {
            try {
              final event = jsonDecode(data) as Map<String, dynamic>;
              if (_controller != null && !_controller!.isClosed) {
                _controller!.add(event);
              }
            } catch (_) {
              // Ignore non-JSON messages (e.g. "pong")
            }
          }
        },
        onDone: () {
          if (!isCurrent()) return;
          _channel = null; // mark as dead so connect() can detect it on resume
          // A working socket that dropped: reconnect after 3 seconds. One
          // that never opened is a failed attempt and backs off.
          // Pass the current generation so stale timers self-cancel.
          if (opened) {
            _scheduleReconnect(userId, token, generation,
                const Duration(seconds: 3));
          } else {
            _retryAfterFailure(userId, token, generation, attempt);
          }
        },
        onError: (error) {
          if (!isCurrent()) return;
          _channel = null; // mark as dead
          _retryAfterFailure(userId, token, generation, attempt);
        },
        cancelOnError: false,
      );

      // Send a ping every 30 seconds to keep connection alive.
      // Wrap in try/catch: after Android Doze kills the socket, `_channel`
      // can stay non-null with a broken sink — adding to it then throws
      // synchronously every 30 s, which can starve the event loop and
      // freeze the UI. On error, drop the channel so the next resume (or
      // onDone) reconnects cleanly.
      _pingTimer?.cancel();
      _pingTimer = Timer.periodic(const Duration(seconds: 30), (_) {
        try {
          _channel?.sink.add('ping');
        } catch (_) {
          _channel = null;
        }
      });
    } catch (e) {
      if (!isCurrent()) return;
      // Retry connection after delay
      _retryAfterFailure(userId, token, generation, attempt);
    }
  }

  void disconnect() {
    _generation++; // Invalidate all pending reconnect callbacks
    _reconnectTimer?.cancel();
    _pingTimer?.cancel();
    _channel?.sink.close();
    _controller?.close();
    _connectedUserId = null;
    _connectedToken = null;
    _channel = null;
  }

  bool get isConnected => _channel != null;
}
