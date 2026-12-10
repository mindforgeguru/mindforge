import 'dart:async' show unawaited;

import 'package:dio/dio.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/widgets.dart' show WidgetsBinding;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../../../core/api/api_client.dart';
import '../../../core/api/websocket_client.dart';
import '../../../core/services/analytics.dart';
import '../../../core/services/crash_reporter.dart';
import '../../../core/services/notification_service.dart';
import '../../../core/utils/api_error.dart';
import '../../../core/utils/constants.dart';

// ─── State ────────────────────────────────────────────────────────────────────

class AuthState {
  final String? token;
  final String? role;
  final int? userId;
  final String? username;
  final String? profilePicUrl;
  // The logged-in user's school, used to brand the UI. Both null for the
  // platform owner (who belongs to no school).
  final int? schoolId;
  final String? schoolName;
  final bool isLoading;
  final String? error;

  const AuthState({
    this.token,
    this.role,
    this.userId,
    this.username,
    this.profilePicUrl,
    this.schoolId,
    this.schoolName,
    this.isLoading = false,
    this.error,
  });

  bool get isLoggedIn => token != null;

  AuthState copyWith({
    String? token,
    String? role,
    int? userId,
    String? username,
    String? profilePicUrl,
    int? schoolId,
    String? schoolName,
    bool? isLoading,
    String? error,
    bool clearError = false,
    bool clearToken = false,
    bool clearProfilePic = false,
  }) {
    return AuthState(
      token: clearToken ? null : (token ?? this.token),
      role: clearToken ? null : (role ?? this.role),
      userId: clearToken ? null : (userId ?? this.userId),
      username: clearToken ? null : (username ?? this.username),
      profilePicUrl: clearToken || clearProfilePic
          ? null
          : (profilePicUrl ?? this.profilePicUrl),
      schoolId: clearToken ? null : (schoolId ?? this.schoolId),
      schoolName: clearToken ? null : (schoolName ?? this.schoolName),
      isLoading: isLoading ?? this.isLoading,
      error: clearError ? null : (error ?? this.error),
    );
  }
}

// ─── Notifier ─────────────────────────────────────────────────────────────────

class AuthNotifier extends StateNotifier<AuthState> {
  final ApiClient _api;
  final WebSocketClient _ws;
  final FlutterSecureStorage _storage;

  AuthNotifier(this._api, this._ws, this._storage) : super(const AuthState()) {
    // Wire 401 responses to immediately clear state → router redirects to login.
    _api.onUnauthorized = _endSession;
    _restoreSession();
    // Keep the FCM token current across token rotations (e.g. new device SIM).
    // Wrapped in try-catch: Firebase may not be initialized in test environments;
    // a missing refresh listener only means FCM tokens won't auto-renew.
    try {
      NotificationService.onTokenRefresh(_registerFcmToken);
    } catch (_) {}
  }

  /// Ends the session; with a [reason] (e.g. the school was suspended, #26)
  /// the login screen shows it.
  void _endSession([String? reason]) {
    // Requests still in flight when the session ended come back 401 and end
    // it again with no reason — that must not wipe the reason already given.
    if (reason == null && !state.isLoggedIn) return;
    state = const AuthState();
    if (reason == null) return;
    // The login screen shows auth errors when they *change* while it is up.
    // Signing out is what sends the router there, so set the reason only
    // once it has had a frame to mount and start listening.
    WidgetsBinding.instance.endOfFrame
        .then((_) => WidgetsBinding.instance.endOfFrame)
        .then((_) {
      if (mounted && !state.isLoggedIn) state = AuthState(error: reason);
    });
  }

  /// Fire-and-forget: send the device's FCM token to the backend so it can
  /// send push notifications to this user. Failures are swallowed — a missing
  /// FCM token only means no push notifications, not a broken session.
  Future<void> _registerFcmToken(String token) async {
    try {
      await _api.updateFcmToken(token);
    } catch (_) {}
  }

  Future<void> _restoreSession() async {
    String? token, role, userIdStr, username, profilePicUrl, refreshToken,
        schoolIdStr, schoolName;
    try {
      token        = await _storage.read(key: AppConstants.tokenStorageKey);
      role         = await _storage.read(key: AppConstants.roleStorageKey);
      userIdStr    = await _storage.read(key: AppConstants.userIdStorageKey);
      username     = await _storage.read(key: AppConstants.usernameStorageKey);
      profilePicUrl = await _storage.read(key: AppConstants.profilePicUrlStorageKey);
      refreshToken = await _storage.read(key: AppConstants.refreshTokenStorageKey);
      schoolIdStr  = await _storage.read(key: AppConstants.schoolIdStorageKey);
      schoolName   = await _storage.read(key: AppConstants.schoolNameStorageKey);
    } catch (_) {
      // Keychain unavailable (e.g. macOS debug without signing) — start fresh
      return;
    }

    if (token == null || role == null) return;

    // Restore from cache immediately — no network call here.
    // If the access token is expired the 401 interceptor will refresh it on
    // the first API call. The refresh mutex in ApiClient ensures concurrent
    // 401s (e.g. 5 dashboard providers firing at once) trigger only ONE
    // refresh; all others wait and retry with the new token.
    _api.setCachedTokens(token: token, refreshToken: refreshToken);

    final restoredUserId = userIdStr != null ? int.tryParse(userIdStr) : null;
    state = AuthState(
      token: token,
      role: role,
      userId: restoredUserId,
      username: username,
      profilePicUrl: profilePicUrl,
      schoolId: schoolIdStr != null ? int.tryParse(schoolIdStr) : null,
      schoolName: schoolName,
    );

    if (restoredUserId != null) {
      unawaited(CrashReporter.setUser(userId: restoredUserId, role: role));
      unawaited(Analytics.setUser(userId: restoredUserId, role: role));
    }

    // Register FCM token now that we have a valid session.
    final fcmToken = await NotificationService.getToken();
    if (fcmToken != null) unawaited(_registerFcmToken(fcmToken));

    unawaited(_refreshIdentity());
  }

  /// Brings the cached photo and username up to date with the server.
  ///
  /// A restored session showed whatever was stored on the phone, for good: a
  /// photo an admin removed (or that was changed on another device) and a
  /// username an admin renamed stayed on screen indefinitely. Runs in the
  /// background after restore; a failure just leaves the cached values.
  Future<void> _refreshIdentity() async {
    try {
      final me = await _api.getMe();
      final pic = me['profile_pic_url'] as String?;
      final name = me['username'] as String?;
      if (state.token == null) return; // logged out meanwhile
      state = state.copyWith(
        profilePicUrl: pic,
        clearProfilePic: pic == null,
        username: name,
      );
      try {
        if (pic == null) {
          await _storage.delete(key: AppConstants.profilePicUrlStorageKey);
        } else {
          await _storage.write(
              key: AppConstants.profilePicUrlStorageKey, value: pic);
        }
        if (name != null) {
          await _storage.write(key: AppConstants.usernameStorageKey, value: name);
        }
      } catch (_) {}
    } catch (_) {}
  }

  /// Signs in, optionally with a second factor.
  ///
  /// Throws [MfaRequiredException] when the account is enrolled and no code was
  /// supplied. That is a normal branch, not an error state — the caller shows
  /// the code prompt and calls back with [mfaCode] or [recoveryCode]. It is
  /// deliberately not folded into `state.error`, so the login screen does not
  /// flash "invalid credentials" at someone whose password was correct.
  Future<void> login(String username, String mpin,
      {int? schoolId, String? mfaCode, String? recoveryCode}) async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final data = await _api.login(username, mpin,
          schoolId: schoolId, mfaCode: mfaCode, recoveryCode: recoveryCode);
      final token = data['access_token'] as String;
      final refreshToken = data['refresh_token'] as String?;
      final role = data['role'] as String;
      final userId = data['user_id'] as int;
      final uname = data['username'] as String;
      final resolvedSchoolId = data['school_id'] as int?;
      final schoolName = data['school_name'] as String?;

      try {
        await _storage.write(key: AppConstants.tokenStorageKey, value: token);
        if (refreshToken != null) {
          await _storage.write(
              key: AppConstants.refreshTokenStorageKey, value: refreshToken);
        }
        await _storage.write(key: AppConstants.roleStorageKey, value: role);
        await _storage.write(
            key: AppConstants.userIdStorageKey, value: userId.toString());
        await _storage.write(
            key: AppConstants.usernameStorageKey, value: uname);
        if (resolvedSchoolId != null) {
          await _storage.write(
              key: AppConstants.schoolIdStorageKey,
              value: resolvedSchoolId.toString());
        }
        if (schoolName != null) {
          await _storage.write(
              key: AppConstants.schoolNameStorageKey, value: schoolName);
        }
      } catch (_) {
        // Keychain unavailable (e.g. macOS debug without signing) — session is
        // held in memory only; will not persist across app restarts.
      }
      _api.setCachedTokens(token: token, refreshToken: refreshToken);

      // Fetch the saved profile pic for every role. The backend /me returns it
      // for any user, so a fresh login on a new device restores the avatar that
      // was uploaded elsewhere (students/parents were previously skipped here,
      // which is why their pic was missing after logging in on a new phone).
      String? profilePicUrl;
      try {
        final me = await _api.getMe();
        profilePicUrl = me['profile_pic_url'] as String?;
        try {
          // Clear a stale stored photo too, or the next restart restores it.
          if (profilePicUrl != null) {
            await _storage.write(
                key: AppConstants.profilePicUrlStorageKey,
                value: profilePicUrl);
          } else {
            await _storage.delete(key: AppConstants.profilePicUrlStorageKey);
          }
        } catch (_) {}
      } catch (_) {}

      state = AuthState(
        token: token,
        role: role,
        userId: userId,
        username: uname,
        profilePicUrl: profilePicUrl,
        schoolId: resolvedSchoolId,
        schoolName: schoolName,
      );

      unawaited(CrashReporter.setUser(userId: userId, role: role));
      unawaited(Analytics.setUser(userId: userId, role: role));
      unawaited(Analytics.logEvent('login', {'role': role}));

      // Register FCM token after successful login.
      final fcmToken = await NotificationService.getToken();
      if (fcmToken != null) unawaited(_registerFcmToken(fcmToken));
    } catch (e) {
      // A 401 carrying `mfa_required` means the password was right and the
      // second factor is outstanding. Surfaced as an exception rather than an
      // error state so the screen can branch to the code prompt instead of
      // telling the user their credentials were wrong.
      if (_isMfaRequired(e)) {
        state = state.copyWith(isLoading: false, clearError: true);
        throw const MfaRequiredException();
      }
      state = state.copyWith(isLoading: false, error: _parseError(e));
    }
  }

  bool _isMfaRequired(Object e) {
    if (e is! DioException) return false;
    if (e.response?.statusCode != 401) return false;
    final data = e.response?.data;
    return data is Map && data['detail'] == 'mfa_required';
  }

  /// Called after a successful photo upload to update in-memory + storage.
  Future<void> updateProfilePicUrl(String url) async {
    try {
      await _storage.write(key: AppConstants.profilePicUrlStorageKey, value: url);
    } catch (_) {}
    state = state.copyWith(profilePicUrl: url);
  }

  /// Re-fetch the current user's profile from /me (e.g. on pull-to-refresh of
  /// a profile screen) so a photo uploaded on another device shows up here.
  Future<void> refreshProfile() async {
    try {
      final me = await _api.getMe();
      final url = me['profile_pic_url'] as String?;
      if (url != null && url != state.profilePicUrl) {
        try {
          await _storage.write(
              key: AppConstants.profilePicUrlStorageKey, value: url);
        } catch (_) {}
        state = state.copyWith(profilePicUrl: url);
      }
    } catch (_) {
      // Best-effort; pull-to-refresh should never surface an error here.
    }
  }

  Future<void> updateUsername(String newUsername) async {
    try {
      await _storage.write(key: AppConstants.usernameStorageKey, value: newUsername);
    } catch (_) {}
    state = state.copyWith(username: newUsername);
  }

  Future<bool> register(String username, String mpin, String role,
      {int? schoolId,
      String? phone,
      String? email,
      String? parentUsername,
      String? parentMpin,
      int? grade,
      List<String>? additionalSubjects,
      List<String>? teachableSubjects}) async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      await _api.register(username, mpin, role,
          schoolId: schoolId,
          phone: phone,
          email: email,
          parentUsername: parentUsername,
          parentMpin: parentMpin,
          grade: grade,
          additionalSubjects: additionalSubjects,
          teachableSubjects: teachableSubjects);
      state = state.copyWith(isLoading: false);
      return true;
    } catch (e) {
      state = state.copyWith(isLoading: false, error: _parseError(e));
      return false;
    }
  }

  Future<void> logout() async {
    // Delete the FCM token from Firebase so the device stops receiving pushes.
    // Do this before hitting the server so the token is dead even if the
    // network call fails.
    try {
      await FirebaseMessaging.instance.deleteToken();
    } catch (_) {}

    // Revoke the access + refresh tokens server-side before clearing local
    // state. The server also clears the stored FCM token on this call.
    // Bounded await: the call needs the cached token to still be present (so
    // we can't unawait it and clear the cache underneath it), but a slow or
    // down server must not hang the user on a logout spinner — cap it at 3s.
    // The local token wipe below is what actually ends the session here.
    try {
      await _api.logoutOnServer().timeout(const Duration(seconds: 3));
    } catch (_) {}
    _api.clearCachedTokens();
    _ws.disconnect();
    try {
      await _storage.deleteAll();
    } catch (_) {}
    unawaited(CrashReporter.clearUser());
    unawaited(Analytics.clearUser());
    state = const AuthState();
  }

  String _parseError(Object e) => authErrorMessage(e);
}

// ─── Providers ────────────────────────────────────────────────────────────────

final authProvider = StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  final api = ref.watch(apiClientProvider);
  final ws = ref.read(webSocketClientProvider);
  return AuthNotifier(
    api,
    ws,
    const FlutterSecureStorage(
      aOptions: AndroidOptions(encryptedSharedPreferences: true),
    ),
  );
});


/// Thrown by [AuthNotifier.login] when the account is enrolled in two-factor
/// and no code was supplied. Not an error — the expected first leg of an
/// enrolled sign-in.
class MfaRequiredException implements Exception {
  const MfaRequiredException();
  @override
  String toString() => 'MfaRequiredException';
}

/// What a failed sign-in or registration shows the user.
String authErrorMessage(Object e) {
  if (e is DioException) {
    if (e.type == DioExceptionType.connectionError ||
        e.type == DioExceptionType.unknown) {
      return 'Unable to connect to the server. Please check your internet connection and try again.';
    }
    if (e.type == DioExceptionType.connectionTimeout ||
        e.type == DioExceptionType.receiveTimeout) {
      return 'Connection timed out. Please try again.';
    }
    final status = e.response?.statusCode;
    if (status == 403) {
      // Pending approval and deactivation are both 403s; the server says
      // which. Fall back to the old text only when it gives no reason.
      final data = e.response?.data;
      final detail = data is Map ? data['detail'] : null;
      return detail is String && detail.isNotEmpty
          ? detail
          : 'Your account is pending admin approval.';
    }
    if (status == 401) {
      // The server says which check failed: a wrong parent MPIN while
      // registering, or a wrong authenticator/recovery code, all showed
      // "Invalid username or MPIN." (2026-12-10).
      final data = e.response?.data;
      final detail = data is Map ? data['detail'] : null;
      return detail is String && detail.isNotEmpty && detail != 'mfa_required'
          ? detail
          : 'Invalid username or MPIN.';
    }
    // Pull a human message out of the body WITHOUT assuming its shape. The
    // body may be a Map ({"detail": "..."} or FastAPI's 422
    // {"detail": [{"msg": ...}]}), a String (an HTML/plain 5xx page from the
    // Railway edge when the backend is cold/restarting), or null. Indexing a
    // String with ['detail'] throws, so the old code could crash here and
    // surface the opaque fallback — guard every access.
    final data = e.response?.data;
    // The shared reader drops Pydantic's "Value error, " prefix, which
    // showed as "Value error, Enter a phone number with 7 to 15 digits."
    if (data is Map && data['detail'] != null) return apiErrorMessage(e);
    // Recognised as an HTTP error but with no usable body — surface the
    // status code so a field failure is diagnosable instead of opaque.
    if (status != null) return 'Request failed (HTTP $status). Please try again.';
    return 'Request failed. Please try again.';
  }
  // Non-Dio error (e.g. an unexpected client-side failure after the network
  // call returned). Report it to Crashlytics so we capture the stack trace
  // from the field, and include the type so it's not a blind dead-end.
  unawaited(CrashReporter.recordError(e, StackTrace.current));
  return 'Something went wrong (${e.runtimeType}). Please try again.';
}
