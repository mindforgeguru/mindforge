import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Stops the phone auto-locking while an online test is open.
///
/// Leaving the app ends a single-attempt test, and iOS/Android treat an
/// auto-lock as leaving: the app is backgrounded and the attempt submitted.
/// A student reading a long question without touching the screen for 30 s
/// lost the test that way. The native side sets the iOS idle timer off /
/// Android FLAG_KEEP_SCREEN_ON (AppDelegate.swift, MainActivity.kt).
///
/// A deliberate press of the lock button still ends the test, as the
/// "Before you begin" notice says.
class KeepAwake {
  KeepAwake._();

  static const MethodChannel _channel =
      MethodChannel('com.mindforge.mindforge/keep_awake');

  static Future<void> set(bool enabled) async {
    if (kIsWeb) return;
    try {
      await _channel.invokeMethod<void>('setKeepAwake', {'enabled': enabled});
      if (kDebugMode) debugPrint('KeepAwake: $enabled');
    } on MissingPluginException {
      if (kDebugMode) debugPrint('KeepAwake: no native handler');
      // No handler (tests, desktop) — nothing to keep awake.
    } catch (e) {
      debugPrint('KeepAwake.set($enabled) failed: $e');
    }
  }
}
