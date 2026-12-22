import 'package:dio/dio.dart' as dio_pkg;
import 'package:dio/dio.dart';
import 'package:dio/io.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:meta/meta.dart';

import '../security/ssl_pinning.dart';
import '../services/notification_service.dart';
import '../utils/constants.dart';
import '../providers/school_subjects_provider.dart' show SchoolSubject;

final apiClientProvider = Provider<ApiClient>((ref) => ApiClient());

const _androidOptions = AndroidOptions(encryptedSharedPreferences: true);

/// Thrown by [ApiClient.deleteMyAccount] when the server returns 409 because
/// the current (parent) account is linked to more than one student and the
/// cascade would remove multiple accounts at once. The frontend surfaces the
/// server's `detail` field to the user so they know what to do.
class DioMultiChildException implements Exception {
  final String message;
  const DioMultiChildException(this.message);
  @override
  String toString() => 'DioMultiChildException: $message';
}

/// Whether a failed request may be sent again.
///
/// Reads (GET, HEAD, OPTIONS) are safe to repeat. A write is only re-sent
/// when repeating it cannot apply it twice: it carries an idempotency key
/// the server dedupes on, or the failure shows the connection was never
/// made (DNS failure, refused, no route), so the server never saw it.
/// A write that failed after it was sent (a reply lost mid-flight) is not
/// retried: the server may have applied it, and a second send made a
/// duplicate test or deck, or turned a success into a 409/404 error.
@visibleForTesting
bool shouldRetryRequest(DioException error) {
  final type = error.type;
  if (type != DioExceptionType.connectionError &&
      type != DioExceptionType.unknown) {
    return false;
  }
  final options = error.requestOptions;
  final method = options.method.toUpperCase();
  if (method == 'GET' || method == 'HEAD' || method == 'OPTIONS') return true;
  final hasKey = options.headers.keys
      .any((k) => k.toLowerCase() == 'x-idempotency-key');
  if (hasKey) return true;
  if (type != DioExceptionType.connectionError) return false;
  final cause = '${error.error ?? ''} ${error.message ?? ''}';
  return _neverConnected.any(cause.contains);
}

/// Every page of a paged list, fetched [pageSize] at a time until a short
/// page comes back. Attendance is one row per period, so the 200-row cap the
/// screens used covered about 25 school days: earlier months showed as empty
/// and the breakdown chart counted only the newest rows. [maxPages] stops a
/// misbehaving server from looping forever.
Future<List<dynamic>> fetchAllPages(
  Future<List<dynamic>> Function(int skip, int limit) page, {
  int pageSize = 200,
  int maxPages = 50,
  int? maxRows,
}) async {
  final all = <dynamic>[];
  for (var i = 0; i < maxPages; i++) {
    final want = maxRows == null ? pageSize : maxRows - all.length;
    if (want <= 0) break;
    final size = want < pageSize ? want : pageSize;
    final rows = await page(all.length, size);
    all.addAll(rows);
    if (rows.length < size) break;
  }
  return all;
}

const _neverConnected = [
  'Failed host lookup',
  'Connection refused',
  'Network is unreachable',
  'No route to host',
];

class ApiClient {
  late final Dio _dio;
  final _storage = const FlutterSecureStorage(
    aOptions: _androidOptions,
  );

  @visibleForTesting
  Dio get dio => _dio;

  // In-memory token cache — avoids hitting the Android Keystore on every
  // request, which can be slow right after a phone unlock.
  String? _cachedToken;
  String? _cachedRefreshToken;

  // Refresh mutex — at most one POST /auth/refresh in-flight at a time.
  // Concurrent 401 responses share this future; they all wait for the single
  // refresh to complete, then retry with the new token. Without this, 5+
  // simultaneous dashboard requests each get 401, each trigger a refresh,
  // the second one fails (token already rotated), and the user gets logged out.
  Future<String?>? _refreshFuture;

  /// Called when the server returns 401 (token expired / revoked).
  /// AuthNotifier sets this to its logout callback so the router
  /// redirects to login without the user having to do anything.
  /// Ends the signed-in session. [reason] is a message for the user when the
  /// server said why (e.g. the school was suspended), else null.
  void Function([String? reason])? onUnauthorized;

  /// Prime the in-memory cache after login or token refresh so that
  /// the first request after a phone unlock does not block on storage.
  void setCachedTokens({String? token, String? refreshToken}) {
    if (token != null) _cachedToken = token;
    if (refreshToken != null) _cachedRefreshToken = refreshToken;
  }

  /// An MPIN change ends every session server-side, this one included, and
  /// the response carries a replacement pair. Without storing it the next
  /// request 401s and the user is logged out for changing their MPIN.
  Future<void> _adoptReissuedSession(dynamic body) async {
    if (body is! Map) return;
    final token = body['access_token'] as String?;
    final refresh = body['refresh_token'] as String?;
    if (token == null) return;
    setCachedTokens(token: token, refreshToken: refresh);
    try {
      await _storage.write(key: AppConstants.tokenStorageKey, value: token);
      if (refresh != null) {
        await _storage.write(key: AppConstants.refreshTokenStorageKey, value: refresh);
      }
    } catch (_) {}
    // Ending every session also takes the phone's push token off the account
    // (a lost or signed-in-elsewhere phone kept getting notifications). This
    // phone stays signed in, so put its token back. Best effort: no Firebase
    // (tests, web without a token) only means no pushes.
    try {
      final push = await NotificationService.getToken();
      if (push != null) await updateFcmToken(push);
    } catch (_) {}
  }

  /// Clear the cache on logout.
  void clearCachedTokens() {
    _cachedToken = null;
    _cachedRefreshToken = null;
  }

  /// Read-only view of the cached access token. The Dio interceptor updates
  /// this on every successful refresh, so external callers (e.g. the
  /// WebSocket client picking a token for a reconnect) can pull the
  /// freshest token without going through the keystore.
  String? get cachedToken => _cachedToken;

  ApiClient() {
    _dio = Dio(
      BaseOptions(
        baseUrl: AppConstants.apiBaseUrl,
        connectTimeout: const Duration(seconds: 15),
        receiveTimeout: const Duration(seconds: 30),
        headers: {'Content-Type': 'application/json'},
      ),
    );

    // Retry interceptor — retries connection-level failures (DNS, socket, timeout)
    // with exponential backoff before surfacing the error to the UI.
    _dio.interceptors.add(
      InterceptorsWrapper(
        onError: (DioException error, handler) async {
          // Only retry connection-level failures, not timeouts (retrying a
          // timed-out request just multiplies the wait time for the user),
          // and never re-send a write the server may already have applied.
          if (shouldRetryRequest(error)) {
            final attempt =
                error.requestOptions.extra['_retryCount'] as int? ?? 0;
            if (attempt < 3) {
              error.requestOptions.extra['_retryCount'] = attempt + 1;
              // Exponential backoff: 1 s, 2 s, 4 s
              await Future.delayed(Duration(seconds: 1 << attempt));
              try {
                final response =
                    await _dio.fetch(_withFreshBody(error.requestOptions));
                return handler.resolve(response);
              } on DioException catch (e) {
                return handler.next(e);
              }
            }
          }
          return handler.next(error);
        },
      ),
    );

    // JWT interceptor — attaches token and handles 401 with refresh logic
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          // Use in-memory cache to avoid slow Keystore access after unlock.
          try {
            _cachedToken ??=
                await _storage.read(key: AppConstants.tokenStorageKey);
          } catch (_) {}
          if (_cachedToken != null) {
            options.headers['Authorization'] = 'Bearer $_cachedToken';
          }
          return handler.next(options);
        },
        onError: (DioException error, handler) async {
          // A 403 the server marks as session-ending (the school was
          // suspended) signs out with the server's reason. Unmarked it fell
          // through to the generic error view and left the user stuck in a
          // session where every call failed (#26).
          if (error.response?.statusCode == 403 &&
              error.response?.headers.value('x-session-ended') != null) {
            _cachedToken = null;
            _cachedRefreshToken = null;
            try { await _storage.deleteAll(); } catch (_) {}
            final detail = error.response?.data is Map
                ? (error.response!.data as Map)['detail']
                : null;
            onUnauthorized?.call(detail is String ? detail : null);
            return handler.next(error);
          }
          if (error.response?.statusCode == 401) {
            // `mfa_required` is a challenge, not a rejection: the password was
            // correct and the server is asking for the second factor. Passing
            // it through the branch below would wipe stored credentials and
            // fire onUnauthorized — tearing down the session in the middle of a
            // successful sign-in, which is exactly what it did until this was
            // caught by driving the real login screen.
            final mfaChallenge = error.response?.data is Map &&
                (error.response!.data as Map)['detail'] == 'mfa_required';
            if (mfaChallenge) {
              return handler.next(error);
            }

            // Still refused with a token issued a moment ago: the server means
            // this request, not the session. The re-send below comes back
            // through here, and without this stop it looped (refresh, re-send)
            // until the server's lockout ended it (QA 2026-12-20).
            if (error.requestOptions.extra['_retriedAfterRefresh'] == true) {
              return handler.next(error);
            }

            // Don't retry the refresh endpoint, the login endpoint, or
            // requests that explicitly opted out.
            if (error.requestOptions.path.contains('/auth/refresh') ||
                error.requestOptions.path.contains('/auth/login') ||
                error.requestOptions.extra['_skipRefresh'] == true) {
              _cachedToken = null;
              _cachedRefreshToken = null;
              try { await _storage.deleteAll(); } catch (_) {}
              onUnauthorized?.call();
              return handler.next(error);
            }

            // De-duplicate concurrent refreshes with a shared future (mutex).
            // If a refresh is already in-flight, wait for it instead of
            // starting another one — prevents the race condition where the
            // second refresh uses an already-rotated token and fails.
            _refreshFuture ??= _executeRefresh()
                .whenComplete(() => _refreshFuture = null);
            final newToken = await _refreshFuture;

            if (newToken != null) {
              final retryOptions = error.requestOptions;
              retryOptions.headers['Authorization'] = 'Bearer $newToken';
              retryOptions.extra['_retriedAfterRefresh'] = true;
              try {
                final response =
                    await _dio.fetch(_withFreshBody(retryOptions));
                return handler.resolve(response);
              } on DioException catch (e) {
                return handler.next(e);
              }
            }
            // newToken == null: the refresh was refused (session already ended)
            // or could not be made (session kept). Either way this request fails.
          }
          return handler.next(error);
        },
      ),
    );

    // SSL certificate pinning — validates server cert fingerprint on every
    // connection. Skipped on web (TLS is handled by the browser) and in
    // debug mode to allow local proxy inspection.
    if (!kIsWeb) {
      applySSLPinning(_dio.httpClientAdapter as IOHttpClientAdapter);
    }
  }

  /// Returns [options] ready to be re-sent, replacing a spent multipart body
  /// with a fresh clone. A [FormData] is finalized the first time it's sent;
  /// on web a finalized FormData throws "The FormData has already been
  /// finalized" (or silently transmits an empty body the server rejects) when
  /// reused. Our retry paths re-fetch `error.requestOptions`, so any upload
  /// that gets retried after a 401-refresh or a connection error must swap in
  /// an unspent copy of the body first.
  RequestOptions _withFreshBody(RequestOptions options) {
    if (options.data is FormData) {
      options.data = (options.data as FormData).clone();
    }
    return options;
  }

  /// Refreshes the access token, sharing a refresh already in flight. Used by
  /// the live-updates socket, which has no request of its own to trigger the
  /// interceptor's refresh.
  Future<String?> refreshSession() {
    return _refreshFuture ??=
        _executeRefresh().whenComplete(() => _refreshFuture = null);
  }

  // ── Internal refresh helper ───────────────────────────────────────────────

  /// Performs a single token refresh. Returns the new access token, or null
  /// when there is none to be had: the refresh token is missing or was refused
  /// (the user is logged out via [onUnauthorized]), or the server could not be
  /// reached (the session is left as it is).
  Future<String?> _executeRefresh() async {
    try {
      _cachedRefreshToken ??=
          await _storage.read(key: AppConstants.refreshTokenStorageKey);
    } catch (_) {}
    final rt = _cachedRefreshToken;
    if (rt == null) {
      _cachedToken = null;
      try { await _storage.deleteAll(); } catch (_) {}
      onUnauthorized?.call();
      return null;
    }
    try {
      final res = await _dio.post(
        '/auth/refresh',
        data: {'refresh_token': rt},
        options: Options(
          headers: {'Authorization': null},
          extra: {'_skipRefresh': true},
        ),
      );
      final body = res.data as Map<String, dynamic>;
      final newToken = body['access_token'] as String;
      final newRefresh = body['refresh_token'] as String?;
      _cachedToken = newToken;
      if (newRefresh != null) _cachedRefreshToken = newRefresh;
      try {
        await _storage.write(key: AppConstants.tokenStorageKey, value: newToken);
        if (newRefresh != null) {
          await _storage.write(key: AppConstants.refreshTokenStorageKey, value: newRefresh);
        }
      } catch (_) {}
      return newToken;
    } catch (e) {
      final status = e is DioException ? e.response?.statusCode : null;
      // 401: the server refused the refresh token. The interceptor's own
      // branch for the refresh endpoint has already ended the session.
      if (status == 401) return null;
      // 403: the account or its school has been shut off.
      if (status == 403) {
        _cachedToken = null;
        _cachedRefreshToken = null;
        try { await _storage.deleteAll(); } catch (_) {}
        onUnauthorized?.call();
        return null;
      }
      // Anything else — no connection, a timeout, a server error — says
      // nothing about the session. Keep the tokens: the refresh token is good
      // for thirty days, and the next request will try again.
      return null;
    }
  }

  // ── Auth ──────────────────────────────────────────────────────────────────

  /// Exchanges a refresh token for a new access token.
  /// Bypasses the JWT interceptor so it doesn't trigger a recursive refresh.
  Future<Map<String, dynamic>> refreshAccessToken(String refreshToken) async {
    final res = await _dio.post(
      '/auth/refresh',
      data: {'refresh_token': refreshToken},
      options: Options(
        headers: {'Authorization': null},
        extra: {'_skipRefresh': true},
      ),
    );
    return res.data as Map<String, dynamic>;
  }

  /// Public, unauthenticated list of active schools for the login/registration
  /// picker. Returns each as {id, name, slug, logo_url}.
  Future<List<Map<String, dynamic>>> getSchools() async {
    final res = await _dio.get('/schools');
    return (res.data as List).cast<Map<String, dynamic>>();
  }

  // ── Owner console ──────────────────────────────────────────────────────────

  /// Every school on the platform with per-role user counts (owner only).
  Future<List<Map<String, dynamic>>> getOwnerSchools() async {
    final res = await _dio.get('/owner/schools');
    return (res.data as List).cast<Map<String, dynamic>>();
  }

  /// Problem reports from every school, open first (owner only).
  /// Every page: the route returns 100 at a time, so older reports were cut.
  Future<List<Map<String, dynamic>>> getOwnerFeedback({bool onlyOpen = false}) async {
    final rows = await fetchAllPages((skip, limit) async {
      final res = await _dio.get('/owner/feedback', queryParameters: {
        'only_open': onlyOpen,
        'skip': skip,
        'limit': limit,
      });
      return res.data as List;
    });
    return rows.cast<Map<String, dynamic>>();
  }

  Future<void> resolveOwnerFeedback(int id) async {
    await _dio.patch('/owner/feedback/$id/resolve');
  }

  Future<Map<String, dynamic>> createSchool({
    required String name,
    String? slug,
    String? contactEmail,
    String? contactPhone,
    String? address,
  }) async {
    final res = await _dio.post('/owner/schools', data: {
      'name': name,
      if (slug != null && slug.isNotEmpty) 'slug': slug,
      if (contactEmail != null && contactEmail.isNotEmpty) 'contact_email': contactEmail,
      if (contactPhone != null && contactPhone.isNotEmpty) 'contact_phone': contactPhone,
      if (address != null && address.isNotEmpty) 'address': address,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateSchool(int schoolId,
      {bool? isActive,
      String? name,
      String? contactEmail,
      String? contactPhone}) async {
    final res = await _dio.patch('/owner/schools/$schoolId', data: {
      if (isActive != null) 'is_active': isActive,
      if (name != null) 'name': name,
      // Sent even when blank: that clears it.
      if (contactEmail != null) 'contact_email': contactEmail,
      if (contactPhone != null) 'contact_phone': contactPhone,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> createSchoolAdmin(
      int schoolId, String username, String mpin) async {
    final res = await _dio.post('/owner/schools/$schoolId/admins', data: {
      'username': username,
      'mpin': mpin,
    });
    return res.data as Map<String, dynamic>;
  }

  /// Signs in. [mfaCode] / [recoveryCode] are only needed for admin and owner
  /// accounts that have enrolled in two-factor — the server replies 401 with
  /// detail `mfa_required` when one is missing, which is how the UI knows to
  /// prompt rather than having to know in advance who is enrolled.
  Future<Map<String, dynamic>> login(String username, String mpin,
      {int? schoolId, String? mfaCode, String? recoveryCode}) async {
    final res = await _dio.post('/auth/login', data: {
      'username': username,
      'mpin': mpin,
      if (schoolId != null) 'school_id': schoolId,
      if (mfaCode != null && mfaCode.isNotEmpty) 'mfa_code': mfaCode,
      if (recoveryCode != null && recoveryCode.isNotEmpty)
        'recovery_code': recoveryCode,
    });
    return res.data as Map<String, dynamic>;
  }

  // ── Two-factor (admin / owner) ─────────────────────────────────────────────

  Future<Map<String, dynamic>> mfaStatus() async {
    final res = await _dio.get('/auth/mfa/status');
    return res.data as Map<String, dynamic>;
  }

  /// Issues a secret and the otpauth:// URI. Does not enable anything — only
  /// [mfaConfirm] does, so an abandoned setup cannot lock the account.
  Future<Map<String, dynamic>> mfaSetup() async {
    final res = await _dio.post('/auth/mfa/setup');
    return res.data as Map<String, dynamic>;
  }

  /// Verifies a code and turns MFA on. The recovery codes come back exactly
  /// once — they are stored hashed and cannot be retrieved again.
  Future<Map<String, dynamic>> mfaConfirm(String code) async {
    final res = await _dio.post('/auth/mfa/confirm', data: {'code': code});
    return res.data as Map<String, dynamic>;
  }

  Future<void> mfaDisable(
      {required String mpin, String? code, String? recoveryCode}) async {
    await _dio.post('/auth/mfa/disable', data: {
      'mpin': mpin,
      if (code != null && code.isNotEmpty) 'code': code,
      if (recoveryCode != null && recoveryCode.isNotEmpty)
        'recovery_code': recoveryCode,
    });
  }

  /// Tells the server to revoke the current access + refresh tokens.
  /// Sends the refresh token in the body so the server can blacklist its
  /// JTI; without this, a captured refresh token could mint new access
  /// tokens after logout. Errors are swallowed — local session is always
  /// cleared regardless.
  Future<void> logoutOnServer() async {
    try {
      _cachedRefreshToken ??=
          await _storage.read(key: AppConstants.refreshTokenStorageKey);
    } catch (_) {}
    try {
      await _dio.post(
        '/auth/logout',
        data: _cachedRefreshToken != null
            ? {'refresh_token': _cachedRefreshToken}
            : null,
        options: Options(extra: {'_skipRefresh': true}),
      );
    } catch (_) {}
  }

  /// Self-service account deletion. Soft-deletes the user server-side and
  /// revokes both tokens. Caller is responsible for clearing local state
  /// afterwards (the standard logout flow does that).
  ///
  /// Throws [DioMultiChildException] when the server returns 409 — that
  /// happens when a parent is linked to more than one student and the
  /// cascade would remove multiple accounts at once.
  Future<void> deleteMyAccount() async {
    try {
      _cachedRefreshToken ??=
          await _storage.read(key: AppConstants.refreshTokenStorageKey);
    } catch (_) {}
    try {
      await _dio.delete(
        '/auth/account',
        data: _cachedRefreshToken != null
            ? {'refresh_token': _cachedRefreshToken}
            : null,
        // Goes through the normal refresh. Opted out of it, a tap after an
        // idle hour got a 401 and only signed the user out: they believed the
        // account was deleted and it wasn't (QA 2026-12-20).
      );
    } on DioException catch (e) {
      if (e.response?.statusCode == 409) {
        final detail = e.response?.data is Map
            ? (e.response!.data['detail']?.toString() ??
                'Cannot delete: multiple linked accounts.')
            : 'Cannot delete: multiple linked accounts.';
        throw DioMultiChildException(detail);
      }
      rethrow;
    }
  }

  Future<Map<String, dynamic>> register(
      String username, String mpin, String role,
      {int? schoolId,
      String? phone,
      String? email,
      String? parentUsername,
      String? parentMpin,
      int? grade,
      List<String>? additionalSubjects,
      List<String>? teachableSubjects}) async {
    final res = await _dio.post('/auth/register', data: {
      'username': username,
      'mpin': mpin,
      'role': role,
      if (schoolId != null) 'school_id': schoolId,
      if (phone != null && phone.isNotEmpty) 'phone': phone,
      if (email != null && email.isNotEmpty) 'email': email,
      if (parentUsername != null && parentUsername.isNotEmpty)
        'parent_username': parentUsername,
      if (parentMpin != null && parentMpin.isNotEmpty)
        'parent_mpin': parentMpin,
      if (grade != null) 'grade': grade,
      if (additionalSubjects != null) 'additional_subjects': additionalSubjects,
      if (teachableSubjects != null) 'teachable_subjects': teachableSubjects,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getMe() async {
    final res = await _dio.get('/auth/me');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> uploadAdminPhoto(
      List<int> bytes, String filename) async {
    final formData = dio_pkg.FormData.fromMap({
      'file': dio_pkg.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final res = await _dio.post('/admin/profile/photo', data: formData);
    return res.data as Map<String, dynamic>;
  }

  Future<void> changeAdminMpin(
      String currentMpin, String newMpin) async {
    final res = await _dio.put('/admin/profile/mpin', data: {
      'current_mpin': currentMpin,
      'new_mpin': newMpin,
    });
    await _adoptReissuedSession(res.data);
  }

  Future<void> editAdminUsername(String newUsername) async {
    await _dio.put('/admin/profile/username', data: {'username': newUsername});
  }

  // ── Teacher ───────────────────────────────────────────────────────────────

  Future<Map<String, dynamic>> uploadTeacherPhoto(
      List<int> bytes, String filename) async {
    final formData = dio_pkg.FormData.fromMap({
      'file': dio_pkg.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final res = await _dio.post('/teacher/profile/photo', data: formData);
    return res.data as Map<String, dynamic>;
  }

  Future<void> changeTeacherMpin(
      String currentMpin, String newMpin) async {
    final res = await _dio.put('/teacher/profile/mpin', data: {
      'current_mpin': currentMpin,
      'new_mpin': newMpin,
    });
    await _adoptReissuedSession(res.data);
  }

  Future<List<dynamic>> getStudentsInGrade(int grade,
      {String? subject, String? date, int? period}) async {
    final res = await _dio.get('/teacher/students', queryParameters: {
      'grade': grade,
      if (subject != null) 'subject': subject,
      if (date != null) 'date': date,
      if (period != null) 'period': period,
    });
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getTeacherAttendance(int grade, {String? date}) async {
    final res = await _dio.get('/teacher/attendance', queryParameters: {
      'grade': grade,
      if (date != null) 'date': date,
    });
    return res.data as List<dynamic>;
  }

  Future<List<String>> getTeacherAttendanceDates(int grade, String month) async {
    final res = await _dio.get('/teacher/attendance/dates', queryParameters: {
      'grade': grade,
      'month': month,
    });
    return (res.data as List<dynamic>).map((e) => e.toString()).toList();
  }

  Future<List<dynamic>> markAttendance(Map<String, dynamic> payload) async {
    final res = await _dio.post('/teacher/attendance', data: payload);
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getTeacherTimetable(int grade, {required String date}) async {
    final res = await _dio.get('/teacher/timetable', queryParameters: {'grade': grade, 'date': date});
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getTeachers() async {
    final res = await _dio.get('/teacher/teachers');
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>?> getTeacherTimetableConfig() async {
    try {
      final res = await _dio.get('/teacher/timetable-config');
      if (res.data == null) return null;
      return res.data as Map<String, dynamic>;
    } catch (_) {
      return null;
    }
  }

  Future<List<dynamic>> getMyTimetable() async {
    final res = await _dio.get('/teacher/my-timetable');
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> createTimetableSlot(Map<String, dynamic> data) async {
    final res = await _dio.post('/teacher/timetable', data: data);
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteTimetable(int grade, String date) async {
    await _dio.post('/teacher/timetable/delete',
        queryParameters: {'grade': grade, 'date': date});
  }

  /// Takes one period off a day; 409 if someone changed it meanwhile.
  Future<void> clearTimetablePeriod(Map<String, dynamic> data) async {
    await _dio.post('/teacher/timetable/clear-period', data: data);
  }

  Future<List<dynamic>> getTeacherGrades({int? grade, String? subject, int? studentId, int skip = 0, int limit = 50}) async {
    final res = await _dio.get('/teacher/grades', queryParameters: {
      if (grade != null) 'grade': grade,
      if (subject != null) 'subject': subject,
      if (studentId != null) 'student_id': studentId,
      if (skip > 0) 'skip': skip,
      if (limit != 50) 'limit': limit,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> createGrade(Map<String, dynamic> data) async {
    final res = await _dio.post('/teacher/grades', data: data);
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getTeacherTests({int? grade, String? testType, int skip = 0, int limit = 20}) async {
    final res = await _dio.get('/teacher/tests', queryParameters: {
      if (grade != null) 'grade': grade,
      if (testType != null) 'test_type': testType,
      'skip': skip,
      'limit': limit,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> generateTest(FormData formData) async {
    final res = await _dio.post(
      '/teacher/tests/generate',
      data: formData,
      // Longer than the server's own limit for a test (285 s), so its message
      // arrives and a paper that was paid for isn't given up on.
      options: Options(receiveTimeout: const Duration(seconds: 300)),
    );
    return res.data as Map<String, dynamic>;
  }

  // ── Teacher database ──────────────────────────────────────────────────────

  Future<List<dynamic>> listOldTestPapers({int? grade, String? subject}) async {
    final res = await _dio.get('/teacher/database/old-tests', queryParameters: {
      if (grade != null) 'grade': grade,
      if (subject != null) 'subject': subject,
    });
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> uploadOldTestPapers(FormData formData) async {
    final res = await _dio.post(
      '/teacher/database/old-tests/upload',
      data: formData,
      options: Options(receiveTimeout: const Duration(seconds: 120)),
    );
    return res.data as List<dynamic>;
  }

  Future<void> deleteOldTestPaper(int id) async {
    await _dio.delete('/teacher/database/old-tests/$id');
  }

  /// Set an old test paper's details by hand. Grade and subject must come from
  /// [AppConstants.grades] / [AppConstants.subjects]; the server rejects others.
  Future<Map<String, dynamic>> updateOldTestPaper(
      int id, {required int grade, required String subject, String? chapter}) async {
    final res = await _dio.patch('/teacher/database/old-tests/$id', data: {
      'grade': grade,
      'subject': subject,
      'chapter': chapter,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> listChapterNames(int grade, String subject) async {
    final res = await _dio.get('/teacher/database/chapters/names',
        queryParameters: {'grade': grade, 'subject': subject});
    return (res.data as List<dynamic>).cast<Map<String, dynamic>>();
  }

  Future<List<dynamic>> listChapterDocuments({int? grade, String? subject}) async {
    final res = await _dio.get('/teacher/database/chapters', queryParameters: {
      if (grade != null) 'grade': grade,
      if (subject != null) 'subject': subject,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> uploadChapterDocument(FormData formData) async {
    final res = await _dio.post(
      '/teacher/database/chapters/upload',
      data: formData,
      options: Options(receiveTimeout: const Duration(seconds: 120)),
    );
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteChapterDocument(int id) async {
    await _dio.delete('/teacher/database/chapters/$id');
  }

  Future<List<dynamic>> listSyllabus({int? grade, String? subject}) async {
    final res = await _dio.get('/teacher/database/syllabus', queryParameters: {
      if (grade != null) 'grade': grade,
      if (subject != null) 'subject': subject,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> uploadSyllabus(FormData formData) async {
    final res = await _dio.post('/teacher/database/syllabus/upload', data: formData,
        options: Options(receiveTimeout: const Duration(seconds: 120)));
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteSyllabus(int id) async {
    await _dio.delete('/teacher/database/syllabus/$id');
  }

  Future<Map<String, dynamic>> getTest(int testId) async {
    final res = await _dio.get('/teacher/tests/$testId');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getTestPdfUrls(int testId) async {
    final res = await _dio.get('/teacher/tests/$testId/pdf-urls');
    return res.data as Map<String, dynamic>;
  }

  Future<List<int>> downloadTestPdf(int testId) async {
    final res = await _dio.get<List<int>>(
      '/teacher/tests/$testId/download-pdf',
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data!;
  }

  Future<List<int>> downloadAnswerKeyPdf(int testId) async {
    final res = await _dio.get<List<int>>(
      '/teacher/tests/$testId/download-answer-key',
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data!;
  }

  Future<List<dynamic>> getTestSubmissions(int testId) async {
    final res = await _dio.get('/teacher/tests/$testId/submissions');
    return res.data as List<dynamic>;
  }

  /// One student's answers on an online test, as their review shows them.
  Future<Map<String, dynamic>> getSubmissionAnswers(
      int testId, int submissionId) async {
    final res =
        await _dio.get('/teacher/tests/$testId/submissions/$submissionId');
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getTestGrades(int testId) async {
    final res = await _dio.get('/teacher/tests/$testId/grades');
    return res.data as List<dynamic>;
  }

  /// [cleared]: students whose earlier mark was erased, so it is removed.
  Future<Map<String, dynamic>> saveOfflineGrades(
      int testId, List<Map<String, dynamic>> grades,
      {List<int> cleared = const []}) async {
    final res = await _dio.post(
      '/teacher/tests/$testId/offline-grades',
      data: {'grades': grades, if (cleared.isNotEmpty) 'cleared': cleared},
    );
    return res.data as Map<String, dynamic>;
  }

  /// [publish] is the state wanted, so a double tap can't flip it back.
  Future<Map<String, dynamic>> publishTest(int testId, {bool? publish}) async {
    final res = await _dio.post('/teacher/tests/$testId/publish',
        queryParameters: {if (publish != null) 'publish': publish});
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateTestQuestions(
      int testId, List<Map<String, dynamic>> questions) async {
    final res = await _dio.put(
      '/teacher/tests/$testId/questions',
      data: {'questions': questions},
    );
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteTest(int testId) async {
    await _dio.delete('/teacher/tests/$testId');
  }

  // ── Student ───────────────────────────────────────────────────────────────

  Future<Map<String, dynamic>> uploadStudentPhoto(
      List<int> bytes, String filename) async {
    final formData = dio_pkg.FormData.fromMap({
      'file': dio_pkg.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final res = await _dio.post('/student/profile/picture', data: formData);
    return res.data as Map<String, dynamic>;
  }

  Future<void> changeStudentMpin(
      String currentMpin, String newMpin) async {
    final res = await _dio.put('/student/profile/mpin', data: {
      'current_mpin': currentMpin,
      'new_mpin': newMpin,
    });
    await _adoptReissuedSession(res.data);
  }

  Future<void> changeParentMpin(
      String currentMpin, String newMpin) async {
    final res = await _dio.put('/parent/profile/mpin', data: {
      'current_mpin': currentMpin,
      'new_mpin': newMpin,
    });
    await _adoptReissuedSession(res.data);
  }

  Future<Map<String, dynamic>> getStudentProfile() async {
    final res = await _dio.get('/student/profile');
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getStudentAttendance({int skip = 0, int limit = 50}) async {
    final res = await _dio.get('/student/attendance', queryParameters: {
      if (skip > 0) 'skip': skip,
      if (limit != 50) 'limit': limit,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> getStudentAttendanceSummary() async {
    final res = await _dio.get('/student/attendance/summary');
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getStudentPresentations() async {
    final res = await _dio.get('/student/presentations');
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getFaculty() async {
    final res = await _dio.get('/student/faculty');
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> getTeacherBio() async {
    final res = await _dio.get('/teacher/profile/bio');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateTeacherBio(String bio) async {
    final res = await _dio.put('/teacher/profile/bio', data: {'bio': bio});
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getClassAttendanceLeaderboard({int limit = 7}) async {
    final res = await _dio.get('/student/attendance/class-leaderboard',
        queryParameters: {'limit': limit});
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getStudentTimetable({required String date}) async {
    final res = await _dio.get('/student/timetable', queryParameters: {'date': date});
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getStudentGrades({String? subject, String? gradeType, int skip = 0, int limit = 50}) async {
    final res = await _dio.get('/student/grades', queryParameters: {
      if (subject != null) 'subject': subject,
      if (gradeType != null) 'grade_type': gradeType,
      if (skip > 0) 'skip': skip,
      if (limit != 50) 'limit': limit,
    });
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getPendingTests() async {
    final res = await _dio.get('/student/tests/pending');
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getStudentOfflineTests() async {
    final res = await _dio.get('/student/tests/offline');
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getStudentCompletedTests() async {
    final res = await _dio.get('/student/tests/completed');
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getChildTests({int? childId}) async {
    final res = await _dio.get('/parent/child/tests', queryParameters: {
      if (childId != null) 'child_id': childId,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> getTestReview(int testId) async {
    final res = await _dio.get('/student/tests/$testId/review');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> submitTest(
      int testId, Map<String, dynamic> answers, bool autoSubmitted) async {
    final res = await _dio.post('/student/tests/$testId/submit', data: {
      'answers': answers,
      'auto_submitted': autoSubmitted,
    });
    return res.data as Map<String, dynamic>;
  }

  /// Start (or resume) the student's single attempt at an online test.
  /// Returns questions, any autosaved answers, and remaining_seconds.
  /// If the deadline has already passed the response carries
  /// is_finalized=true so the caller can show the result dialog.
  Future<Map<String, dynamic>> startTestAttempt(int testId) async {
    final res = await _dio.post('/student/tests/$testId/start');
    return res.data as Map<String, dynamic>;
  }

  /// Autosave the in-progress attempt's answers. Returns remaining_seconds.
  /// Throws DioException with status 410 once the deadline has passed
  /// (server finalizes the attempt at that point).
  Future<Map<String, dynamic>> saveTestAnswers(
      int testId, Map<String, dynamic> answers) async {
    final res = await _dio.post('/student/tests/$testId/save', data: {
      'answers': answers,
    });
    return res.data as Map<String, dynamic>;
  }

  // ── Parent ────────────────────────────────────────────────────────────────

  /// The parent's linked children: student_id, username, grade, profile_pic_url.
  /// Every child call below takes `childId`; without it the server uses the
  /// first child.
  Future<List<dynamic>> getParentChildren() async {
    final res = await _dio.get('/parent/children');
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getChildAttendance(
      {int skip = 0, int limit = 50, int? childId}) async {
    final res = await _dio.get('/parent/child/attendance', queryParameters: {
      if (childId != null) 'child_id': childId,
      if (skip > 0) 'skip': skip,
      if (limit != 50) 'limit': limit,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> getChildAttendanceSummary({int? childId}) async {
    final res = await _dio.get('/parent/child/attendance/summary', queryParameters: {
      if (childId != null) 'child_id': childId,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getChildTimetable({required String date, int? childId}) async {
    final res = await _dio.get('/parent/child/timetable', queryParameters: {
      'date': date,
      if (childId != null) 'child_id': childId,
    });
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getChildGrades(
      {String? subject, String? gradeType, int skip = 0, int limit = 50, int? childId}) async {
    final res = await _dio.get('/parent/child/grades', queryParameters: {
      if (childId != null) 'child_id': childId,
      if (subject != null) 'subject': subject,
      if (gradeType != null) 'grade_type': gradeType,
      if (skip > 0) 'skip': skip,
      if (limit != 50) 'limit': limit,
    });
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getChildPresentations({int? childId}) async {
    final res = await _dio.get('/parent/child/presentations', queryParameters: {
      if (childId != null) 'child_id': childId,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> getChildFees({String? academicYear, int? childId}) async {
    final res = await _dio.get('/parent/fees', queryParameters: {
      if (childId != null) 'child_id': childId,
      if (academicYear != null) 'academic_year': academicYear,
    });
    return res.data as Map<String, dynamic>;
  }

  // ── Admin ─────────────────────────────────────────────────────────────────

  Future<List<dynamic>> getPendingUsers() async {
    final res = await _dio.get('/admin/users/pending');
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getAllUsers({String? role, int? grade}) async {
    final res = await _dio.get('/admin/users', queryParameters: {
      if (role != null) 'role': role,
      if (grade != null) 'grade': grade,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> approveUser(int userId) async {
    final res = await _dio.post('/admin/users/$userId/approve');
    return res.data as Map<String, dynamic>;
  }

  /// A teacher's classes today or later (0 for anyone else), for the warning
  /// before deactivating or removing them.
  Future<int> upcomingClassCount(int userId) async {
    final res = await _dio.get('/admin/users/$userId/upcoming-classes');
    return ((res.data as Map<String, dynamic>)['count'] as num?)?.toInt() ?? 0;
  }

  Future<void> revokeUser(int userId) async {
    await _dio.delete('/admin/users/$userId/revoke');
  }

  Future<void> deletePendingUser(int userId) async {
    await _dio.delete('/admin/users/$userId/pending');
  }

  Future<int> deleteAllPendingUsers() async {
    final res = await _dio.delete('/admin/users/pending');
    final data = res.data;
    if (data is Map && data['deleted'] is int) return data['deleted'] as int;
    return 0;
  }

  // ── Admin: teacher profiles ─────────────────────────────────────────────
  Future<List<dynamic>> getAdminTeachers() async {
    final res = await _dio.get('/admin/teachers');
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> updateTeacherBioAsAdmin(
      int teacherId, String bio) async {
    final res = await _dio.put('/admin/teachers/$teacherId/bio',
        data: {'bio': bio});
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> uploadTeacherPhotoAsAdmin(
      int teacherId, List<int> bytes, String filename) async {
    final formData = dio_pkg.FormData.fromMap({
      'file': dio_pkg.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final res =
        await _dio.post('/admin/teachers/$teacherId/photo', data: formData);
    return res.data as Map<String, dynamic>;
  }

  // ── Parent: faculty ─────────────────────────────────────────────────────
  Future<List<dynamic>> getParentFaculty() async {
    final res = await _dio.get('/parent/faculty');
    return res.data as List<dynamic>;
  }

  // ── Feedback ────────────────────────────────────────────────────────────
  Future<void> submitFeedback({
    required String message,
    String? appVersion,
    String? route,
  }) async {
    await _dio.post('/feedback', data: {
      'message': message,
      if (appVersion != null) 'app_version': appVersion,
      if (route != null) 'route': route,
    });
  }

  Future<List<Map<String, dynamic>>> listFeedback({
    bool onlyOpen = true,
    int skip = 0,
    int limit = 50,
  }) async {
    final res = await _dio.get('/admin/feedback', queryParameters: {
      'only_open': onlyOpen,
      'skip': skip,
      'limit': limit,
    });
    return (res.data as List).cast<Map<String, dynamic>>();
  }

  Future<void> resolveFeedback(int reportId) async {
    await _dio.patch('/admin/feedback/$reportId/resolve');
  }

  Future<Map<String, dynamic>> editUser(int userId, Map<String, dynamic> data) async {
    final res = await _dio.put('/admin/users/$userId', data: data);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> setUserActive(int userId, bool isActive) async {
    final res = await _dio.patch('/admin/users/$userId/active',
        data: {'is_active': isActive});
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getFeeSummaries(String academicYear) async {
    final res = await _dio.get('/admin/fees/summary',
        queryParameters: {'academic_year': academicYear});
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> uploadQrCode(List<int> bytes, String filename, int slot) async {
    final formData = dio_pkg.FormData.fromMap({
      'file': dio_pkg.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final res = await _dio.post('/admin/fees/payment-info/$slot/qr', data: formData);
    return res.data as Map<String, dynamic>;
  }

  /// Upload/replace the school's logo. Returns {'logo_url': ...}.
  Future<Map<String, dynamic>> uploadSchoolLogo(
      List<int> bytes, String filename) async {
    final formData = dio_pkg.FormData.fromMap({
      'file': dio_pkg.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final res = await _dio.post('/admin/school/logo', data: formData);
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getFeeStructures({String? academicYear}) async {
    final res = await _dio.get('/admin/fees/structure', queryParameters: {
      if (academicYear != null) 'academic_year': academicYear,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> createFeeStructure(Map<String, dynamic> data) async {
    final res = await _dio.post('/admin/fees/structure', data: data);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateFeeStructure(
      int id, Map<String, dynamic> data) async {
    final res = await _dio.put('/admin/fees/structure/$id', data: data);
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteFeeStructure(int id) async {
    await _dio.delete('/admin/fees/structure/$id');
  }

  Future<Map<String, dynamic>> recordFeePayment(
    Map<String, dynamic> data, {
    String? idempotencyKey,
  }) async {
    // X-Idempotency-Key lets the backend reject a duplicate of the same
    // payment. It matters because the connection-error retry interceptor
    // above re-POSTs when a response is lost: without the key, a payment that
    // was actually recorded (but whose response never arrived) would be
    // recorded a second time by the retry.
    final res = await _dio.post(
      '/admin/fees/payments',
      data: data,
      options: idempotencyKey == null
          ? null
          : Options(headers: {'X-Idempotency-Key': idempotencyKey}),
    );
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateFeePayment(
      int paymentId, double amount, String? notes) async {
    final res = await _dio.put('/admin/fees/payments/$paymentId', data: {
      'amount': amount,
      if (notes != null && notes.isNotEmpty) 'notes': notes,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteFeePayment(int paymentId) async {
    await _dio.delete('/admin/fees/payments/$paymentId');
  }

  Future<List<dynamic>> getPaymentInfo() async {
    try {
      final res = await _dio.get('/admin/fees/payment-info');
      return res.data as List<dynamic>;
    } catch (_) {
      return [];
    }
  }

  Future<Map<String, dynamic>> updatePaymentInfo(int slot, Map<String, dynamic> data) async {
    final res = await _dio.put('/admin/fees/payment-info/$slot', data: data);
    return res.data as Map<String, dynamic>;
  }

  // ── Academic Year ─────────────────────────────────────────────────────────

  Future<List<dynamic>> getAcademicYears() async {
    final res = await _dio.get('/admin/academic-years');
    return res.data as List<dynamic>;
  }

  /// Set which grades this school teaches (#5). 422 with a reason when a
  /// grade still has students.
  Future<List<int>> setSchoolGrades(List<int> grades) async {
    final res = await _dio.put('/admin/school/grades', data: {'grades': grades});
    return [
      for (final g in (res.data as Map)['grades_offered'] as List) (g as num).toInt()
    ];
  }

  /// Set the subjects this school teaches. [expected] is the list the admin
  /// was looking at: 409 when another admin changed it meanwhile. 422 with a
  /// reason for a second copy of a subject, or a grade left with none.
  Future<void> setSchoolSubjects(List<SchoolSubject> subjects,
      {required List<SchoolSubject> expected}) async {
    await _dio.put('/admin/school/subjects', data: {
      'subjects': [for (final s in subjects) s.toJson()],
      'expected': [for (final s in expected) s.toJson()],
    });
  }

  /// Set the exam board the AI writes for: ICSE, CBSE or a typed name.
  /// 422 with a reason when the typed name isn't usable.
  Future<String> setSchoolBoard(String board) async {
    final res = await _dio.put('/admin/school/board', data: {'board': board});
    return (res.data as Map)['board'] as String;
  }

  Future<Map<String, dynamic>?> getCurrentAcademicYear() async {
    final res = await _dio.get('/admin/academic-years/current');
    return res.data as Map<String, dynamic>?;
  }

  /// [expectedYearId] is the year the admin saw and is closing; the server
  /// refuses (409) if that year was already closed, e.g. by a double tap.
  Future<Map<String, dynamic>> startNewAcademicYear({int? expectedYearId}) async {
    final res = await _dio.post('/admin/academic-years/new',
        queryParameters: {
          if (expectedYearId != null) 'expected_year_id': expectedYearId,
        });
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> initAcademicYear() async {
    final res = await _dio.post('/admin/academic-years/init');
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getUsersByYear(int yearId, {String? role}) async {
    final res = await _dio.get('/admin/academic-years/$yearId/users',
        queryParameters: {if (role != null) 'role': role});
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>?> getTimetableConfig() async {
    final res = await _dio.get('/admin/timetable/config');
    return res.data as Map<String, dynamic>?;
  }

  Future<Map<String, dynamic>> updateTimetableConfig(Map<String, dynamic> data) async {
    final res = await _dio.put('/admin/timetable/config', data: data);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> clearTimetableSlots({int? grade}) async {
    final res = await _dio.delete(
      '/admin/timetable/slots',
      queryParameters: grade != null ? {'grade': grade} : null,
    );
    return res.data as Map<String, dynamic>;
  }

  // ── Homework (Teacher) ────────────────────────────────────────────────────

  Future<List<dynamic>> getTeacherHomework({int? grade}) async {
    final res = await _dio.get('/teacher/homework', queryParameters: {
      if (grade != null) 'grade': grade,
    });
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> createHomework(Map<String, dynamic> data) async {
    final res = await _dio.post('/teacher/homework', data: data);
    return res.data as Map<String, dynamic>;
  }

  /// Record a grade-wide "no homework today" marker — satisfies the daily
  /// assign-homework workflow step without creating a student-facing task.
  Future<Map<String, dynamic>> markNoHomework(int grade) async {
    final res = await _dio.post('/teacher/homework/none', data: {'grade': grade});
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteHomework(int homeworkId) async {
    await _dio.delete('/teacher/homework/$homeworkId');
  }

  // ── Homework completions (Teacher) ────────────────────────────────────────

  Future<Map<String, dynamic>> listHomeworkCompletions(int homeworkId) async {
    final res = await _dio.get('/teacher/homework/$homeworkId/completions');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> upsertHomeworkCompletions(
      int homeworkId, List<Map<String, dynamic>> records) async {
    final res = await _dio.put(
      '/teacher/homework/$homeworkId/completions',
      data: {'records': records},
    );
    return res.data as Map<String, dynamic>;
  }

  // ── Homework (Student) ────────────────────────────────────────────────────

  Future<List<dynamic>> getStudentHomework() async {
    final res = await _dio.get('/student/homework');
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getStudentHomeworkCompletions() async {
    final res = await _dio.get('/student/homework/completions');
    return res.data as List<dynamic>;
  }

  // ── Homework (Parent) ─────────────────────────────────────────────────────

  Future<List<dynamic>> getChildHomework({int? childId}) async {
    final res = await _dio.get('/parent/child/homework', queryParameters: {
      if (childId != null) 'child_id': childId,
    });
    return res.data as List<dynamic>;
  }

  Future<List<dynamic>> getChildHomeworkCompletions({int? childId}) async {
    final res = await _dio.get('/parent/child/homework/completions', queryParameters: {
      if (childId != null) 'child_id': childId,
    });
    return res.data as List<dynamic>;
  }

  // ── Broadcast (Teacher) ───────────────────────────────────────────────────

  Future<Map<String, dynamic>> sendBroadcast(Map<String, dynamic> data) async {
    final res = await _dio.post('/teacher/broadcast', data: data);
    return res.data as Map<String, dynamic>;
  }

  Future<List<dynamic>> getTeacherBroadcasts(
      {int skip = 0, int limit = 200}) async {
    final res = await _dio.get('/teacher/broadcast',
        queryParameters: {'skip': skip, 'limit': limit});
    return res.data as List<dynamic>;
  }

  /// The sender only (403 otherwise).
  Future<void> deleteTeacherBroadcast(int id) async {
    await _dio.delete('/teacher/broadcast/$id');
  }

  // ── Broadcasts (Admin) ────────────────────────────────────────────────────

  Future<List<dynamic>> getAdminBroadcasts(
      {int skip = 0, int limit = 200}) async {
    final res = await _dio.get('/admin/broadcasts',
        queryParameters: {'skip': skip, 'limit': limit});
    return res.data as List<dynamic>;
  }

  /// Any broadcast in the school.
  Future<void> deleteAdminBroadcast(int id) async {
    await _dio.delete('/admin/broadcasts/$id');
  }

  // ── Broadcasts (Student) ──────────────────────────────────────────────────

  Future<List<dynamic>> getStudentBroadcasts() async {
    final res = await _dio.get('/student/broadcasts');
    return res.data as List<dynamic>;
  }

  Future<Map<String, dynamic>> getStudentFees({String? academicYear}) async {
    final res = await _dio.get('/student/fees', queryParameters: {
      if (academicYear != null) 'academic_year': academicYear,
    });
    return res.data as Map<String, dynamic>;
  }

  // ── Broadcasts (Parent) ───────────────────────────────────────────────────

  Future<List<dynamic>> getParentBroadcasts({int? childId}) async {
    final res = await _dio.get('/parent/broadcasts', queryParameters: {
      if (childId != null) 'child_id': childId,
    });
    return res.data as List<dynamic>;
  }

  Future<List<int>> downloadPendingFeesReport(String academicYear) async {
    final res = await _dio.get(
      '/admin/reports/pending-fees',
      queryParameters: {'academic_year': academicYear},
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data as List<int>;
  }

  Future<List<int>> downloadStudentLedger(int studentId, String academicYear) async {
    final res = await _dio.get(
      '/admin/reports/student-ledger/$studentId',
      queryParameters: {'academic_year': academicYear},
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data as List<int>;
  }

  /// A grade's attendance or marks PDF (#28); [kind] is 'attendance' or
  /// 'marks'. Without dates the server covers the current academic year.
  Future<List<int>> downloadClassReport(String kind, int grade,
      {String? fromDate, String? toDate}) async {
    final res = await _dio.get(
      '/admin/reports/$kind',
      queryParameters: {
        'grade': grade,
        if (fromDate != null) 'from_date': fromDate,
        if (toDate != null) 'to_date': toDate,
      },
      options: Options(responseType: ResponseType.bytes),
    );
    return res.data as List<int>;
  }

  // ── Dashboard summary endpoints ──────────────────────────────────────────────

  Future<Map<String, dynamic>> getStudentDashboardSummary({String? date}) async {
    final res = await _dio.get('/student/dashboard-summary', queryParameters: {
      if (date != null) 'date': date,
    });
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getTeacherDashboardSummary() async {
    final res = await _dio.get('/teacher/dashboard-summary');
    return res.data as Map<String, dynamic>;
  }

  /// Per-grade workflow snapshot used by the teacher dashboard card.
  /// Shape: { date, is_holiday_for_teacher, grades: [{grade, is_holiday,
  /// attendance_taken, pending_review_homework_ids, can_assign_new_homework,
  /// next_step}] }
  Future<Map<String, dynamic>> getTeacherTodayWorkflow() async {
    final res = await _dio.get('/teacher/today-workflow');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getParentDashboardSummary({String? date, int? childId}) async {
    final res = await _dio.get('/parent/dashboard-summary', queryParameters: {
      if (date != null) 'date': date,
      if (childId != null) 'child_id': childId,
    });
    return res.data as Map<String, dynamic>;
  }

  // ── FCM token registration ───────────────────────────────────────────────────

  Future<void> updateFcmToken(String token) async {
    await _dio.put('/auth/fcm-token', data: {'fcm_token': token});
  }

  // ── XP / Level system ────────────────────────────────────────────────────────

  /// Current student's XP snapshot — total, level, progress, last 10 txns.
  Future<Map<String, dynamic>> getMyXp() async {
    final res = await _dio.get('/xp/me');
    return res.data as Map<String, dynamic>;
  }

  /// Leaderboard. `scope` is 'class' | 'grade' | 'school'.
  Future<Map<String, dynamic>> getLeaderboard({
    String scope = 'grade',
    int limit = 20,
  }) async {
    final res = await _dio.get('/xp/leaderboard', queryParameters: {
      'scope': scope,
      'limit': limit,
    });
    return res.data as Map<String, dynamic>;
  }

  /// Admin/teacher view of any student's XP. Students may only call with
  /// their own id (server enforces — see /api/xp/student/{id}).
  Future<Map<String, dynamic>> getStudentXp(int studentId) async {
    final res = await _dio.get('/xp/student/$studentId');
    return res.data as Map<String, dynamic>;
  }

  /// Admin manual XP adjustment. `amount` may be negative; `reason` required.
  Future<Map<String, dynamic>> adjustStudentXp({
    required int studentId,
    required int amount,
    required String reason,
  }) async {
    final res = await _dio.post('/xp/admin/adjust', data: {
      'student_id': studentId,
      'amount': amount,
      'reason': reason,
    });
    return res.data as Map<String, dynamic>;
  }

  /// Full level table (50 rows seeded by migration 021).
  Future<List<dynamic>> getLevels() async {
    final res = await _dio.get('/xp/levels');
    return res.data as List<dynamic>;
  }

  /// Cosmetic theme catalogue with the current student's lock state.
  Future<Map<String, dynamic>> getThemes() async {
    final res = await _dio.get('/xp/themes');
    return res.data as Map<String, dynamic>;
  }

  /// Pick an unlocked theme. Pass null to revert to the default theme.
  /// Backend returns the refreshed catalogue.
  Future<Map<String, dynamic>> selectTheme(String? themeId) async {
    final res = await _dio.post('/xp/themes/select', data: {
      'theme_id': themeId,
    });
    return res.data as Map<String, dynamic>;
  }

  // ── Auto-presentations ───────────────────────────────────────────────────

  /// Upload a chapter PDF. Backend kicks off Claude in the background and
  /// returns immediately with status=PROCESSING. Poll getPresentation(id)
  /// or listen on WebSocket `presentation_ready` for completion.
  Future<Map<String, dynamic>> uploadChapterPresentation({
    required int grade,
    required String subject,
    required String chapterName,
    required List<int> fileBytes,
    required String filename,
    bool replace = false,
  }) async {
    final formData = dio_pkg.FormData.fromMap({
      'grade': grade,
      'subject': subject,
      'chapter_name': chapterName,
      'replace': replace,
      'file': dio_pkg.MultipartFile.fromBytes(fileBytes, filename: filename),
    });
    final res = await _dio.post(
      '/presentations/upload',
      data: formData,
      options: Options(receiveTimeout: const Duration(seconds: 180)),
    );
    return res.data as Map<String, dynamic>;
  }

  /// Upload an existing PowerPoint (.pptx) deck to teach as-is. No AI — the
  /// backend parses the slides and returns immediately with status=READY.
  /// Paced at 8 slides/period; recommended_periods = ceil(slides / 8).
  Future<Map<String, dynamic>> uploadPresentationDeck({
    required int grade,
    required String subject,
    required String chapterName,
    required List<int> fileBytes,
    required String filename,
    bool replace = false,
  }) async {
    final formData = dio_pkg.FormData.fromMap({
      'grade': grade,
      'subject': subject,
      'chapter_name': chapterName,
      'replace': replace,
      'file': dio_pkg.MultipartFile.fromBytes(fileBytes, filename: filename),
    });
    final res = await _dio.post(
      '/presentations/upload-deck',
      data: formData,
      options: Options(receiveTimeout: const Duration(seconds: 180)),
    );
    return res.data as Map<String, dynamic>;
  }

  /// School-wide list. One item per (teacher, presentation).
  Future<List<dynamic>> listPresentations() async {
    final res = await _dio.get('/presentations/');
    return res.data as List<dynamic>;
  }

  /// School-wide presentation LIBRARY — one item per presentation (not per
  /// teacher-progress). Used by the "Presentations" tab in the teacher
  /// Database screen so any teacher can browse + adopt a deck someone else
  /// generated.
  Future<List<dynamic>> listPresentationLibrary({
    int? grade,
    String? subject,
    bool includeProcessing = false,
  }) async {
    final res = await _dio.get(
      '/presentations/library',
      queryParameters: {
        if (grade != null) 'grade': grade,
        if (subject != null) 'subject': subject,
        if (includeProcessing) 'include_processing': true,
      },
    );
    return res.data as List<dynamic>;
  }

  /// School-wide chapter database with "presentation already exists?" hint.
  /// Use this to let a teacher pick an existing chapter PDF instead of
  /// uploading a fresh copy.
  Future<List<dynamic>> listAvailableChapters({
    int? grade,
    String? subject,
  }) async {
    final res = await _dio.get(
      '/presentations/available-chapters',
      queryParameters: {
        if (grade != null) 'grade': grade,
        if (subject != null) 'subject': subject,
      },
    );
    return res.data as List<dynamic>;
  }

  /// The presentation a chapter already has, or null. One is kept per chapter
  /// for every year; a new one is only made with `replace: true`.
  Future<Map<String, dynamic>?> getExistingPresentation({
    required int grade,
    required String subject,
    required String chapterName,
  }) async {
    final res = await _dio.get('/presentations/existing', queryParameters: {
      'grade': grade,
      'subject': subject,
      'chapter_name': chapterName,
    });
    final data = res.data;
    return data is Map<String, dynamic> ? data : null;
  }

  /// Find-or-create a presentation for an existing chapter document.
  /// Idempotent across teachers (the chapter doc is the dedupe key).
  Future<Map<String, dynamic>> createPresentationFromChapter({
    required int chapterDocumentId,
    String? chapterNameOverride,
    bool replace = false,
  }) async {
    final res = await _dio.post('/presentations/from-chapter', data: {
      'chapter_document_id': chapterDocumentId,
      'replace': replace,
      if (chapterNameOverride != null && chapterNameOverride.isNotEmpty)
        'chapter_name_override': chapterNameOverride,
    });
    return res.data as Map<String, dynamic>;
  }

  /// Full deck for one presentation. Auto-creates the caller's progress row.
  /// The deck as a PowerPoint, with the server's file name
  /// ("grade-8_cubes-and-cube-roots_presentation.pptx").
  Future<({List<int> bytes, String? fileName})> downloadPresentationPptx(
      int id) async {
    final res = await _dio.get<List<int>>(
      '/presentations/$id/pptx',
      options: Options(responseType: ResponseType.bytes),
    );
    return (
      bytes: res.data!,
      fileName: fileNameFromDisposition(res.headers.value('content-disposition')),
    );
  }

  Future<Map<String, dynamic>> getPresentation(int id) async {
    final res = await _dio.get('/presentations/$id');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> adoptPresentation(int id) async {
    final res = await _dio.post('/presentations/$id/adopt');
    return res.data as Map<String, dynamic>;
  }

  /// Remove the current teacher's deck from their dashboard (un-adopt).
  /// Deletes their progress row + their own period logs for this deck.
  Future<void> unadoptPresentation(int id) async {
    await _dio.delete('/presentations/$id/adopt');
  }

  Future<Map<String, dynamic>> patchPresentationSlide(
    int presentationId,
    int slideId, {
    String? title,
    String? bodyMd,
    String? speakerNotes,
  }) async {
    final body = <String, dynamic>{};
    if (title != null) body['title'] = title;
    if (bodyMd != null) body['body_md'] = bodyMd;
    if (speakerNotes != null) body['speaker_notes'] = speakerNotes;
    final res = await _dio.patch(
      '/presentations/$presentationId/slides/$slideId',
      data: body,
    );
    return res.data as Map<String, dynamic>;
  }

  /// Log a period taught. `slidesCoveredTo` is the 0-based index of the
  /// LAST slide finished in this period (advances the caller's pointer).
  Future<Map<String, dynamic>> logPresentationPeriod(
    int presentationId, {
    required String periodDate, // ISO yyyy-MM-dd
    int? periodNumber,
    required int slidesCoveredTo,
    String? notes,
  }) async {
    final res = await _dio.post(
      '/presentations/$presentationId/period-log',
      data: {
        'period_date': periodDate,
        if (periodNumber != null) 'period_number': periodNumber,
        'slides_covered_to': slidesCoveredTo,
        if (notes != null) 'notes': notes,
      },
    );
    return res.data as Map<String, dynamic>;
  }

  /// Edit an existing period log. Unlike [logPresentationPeriod] this never
  /// triggers an auto-quiz — it only corrects the record. Pass `notes: ''`
  /// to clear the notes. Only the fields you pass are changed.
  Future<Map<String, dynamic>> updatePresentationPeriodLog(
    int presentationId,
    int logId, {
    String? periodDate, // ISO yyyy-MM-dd
    int? periodNumber,
    int? slidesCoveredTo,
    String? notes,
  }) async {
    final body = <String, dynamic>{};
    if (periodDate != null) body['period_date'] = periodDate;
    if (periodNumber != null) body['period_number'] = periodNumber;
    if (slidesCoveredTo != null) body['slides_covered_to'] = slidesCoveredTo;
    if (notes != null) body['notes'] = notes;
    final res = await _dio.patch(
      '/presentations/$presentationId/period-log/$logId',
      data: body,
    );
    return res.data as Map<String, dynamic>;
  }

  Future<void> deletePresentation(int id) async {
    await _dio.delete('/presentations/$id');
  }

  /// Re-run generation for a failed auto-quiz (reuses its slide range).
  Future<void> retryAutoQuiz(int testId) async {
    await _dio.post('/presentations/auto-quiz/$testId/retry');
  }
}

/// The file name in a Content-Disposition header (the UTF-8 `filename*`
/// form first), or null.
String? fileNameFromDisposition(String? header) {
  if (header == null) return null;
  final star = RegExp(r"filename\*=UTF-8''([^;]+)", caseSensitive: false)
      .firstMatch(header);
  if (star != null) {
    try {
      return Uri.decodeComponent(star[1]!.trim());
    } catch (_) {}
  }
  final plain =
      RegExp(r'filename="?([^";]+)"?', caseSensitive: false).firstMatch(header);
  return plain?[1]?.trim();
}
