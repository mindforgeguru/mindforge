import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../features/auth/providers/auth_provider.dart';

// ─── Keys ─────────────────────────────────────────────────────────────────────
const _kStudentBroadcast = 'badge_student_broadcast';
const _kTeacherBroadcast = 'badge_teacher_broadcast';
const _kParentBroadcast  = 'badge_parent_broadcast';
const _kStudentTest      = 'badge_student_test';
const _kParentTest       = 'badge_parent_test';
const _kStudentGrade     = 'badge_student_grade';
const _kTeacherGrade     = 'badge_teacher_grade';

// ─── SharedPreferences provider ───────────────────────────────────────────────
final sharedPreferencesProvider = Provider<SharedPreferences>((ref) {
  throw UnimplementedError('Override in ProviderScope');
});

// ─── Generic badge notifier ───────────────────────────────────────────────────
// state = last time the user "saw" this category.
// null means never seen → always show badge if data exists.

class BadgeNotifier extends StateNotifier<DateTime?> {
  final SharedPreferences _prefs;
  final String _key;

  BadgeNotifier(this._prefs, this._key)
      : super(_load(_prefs, _key));

  static DateTime? _load(SharedPreferences p, String k) {
    final s = p.getString(k);
    return s != null ? DateTime.tryParse(s) : null;
  }

  /// Call when the user opens the relevant screen.
  void markSeen() {
    final now = DateTime.now();
    state = now;
    _prefs.setString(_key, now.toIso8601String());
  }
}

// ─── Notifier providers ───────────────────────────────────────────────────────

final studentBroadcastBadgeNotifier =
    StateNotifierProvider<BadgeNotifier, DateTime?>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return BadgeNotifier(prefs, _perUser(_kStudentBroadcast, ref));
});

final teacherBroadcastBadgeNotifier =
    StateNotifierProvider<BadgeNotifier, DateTime?>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return BadgeNotifier(prefs, _perUser(_kTeacherBroadcast, ref));
});

final parentBroadcastBadgeNotifier =
    StateNotifierProvider<BadgeNotifier, DateTime?>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return BadgeNotifier(prefs, _perUser(_kParentBroadcast, ref));
});

final studentTestBadgeNotifier =
    StateNotifierProvider<BadgeNotifier, DateTime?>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return BadgeNotifier(prefs, _perUser(_kStudentTest, ref));
});

final parentTestBadgeNotifier =
    StateNotifierProvider<BadgeNotifier, DateTime?>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return BadgeNotifier(prefs, _perUser(_kParentTest, ref));
});

final studentGradeBadgeNotifier =
    StateNotifierProvider<BadgeNotifier, DateTime?>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return BadgeNotifier(prefs, _perUser(_kStudentGrade, ref));
});

final teacherGradeBadgeNotifier =
    StateNotifierProvider<BadgeNotifier, DateTime?>((ref) {
  final prefs = ref.watch(sharedPreferencesProvider);
  return BadgeNotifier(prefs, _perUser(_kTeacherGrade, ref));
});

/// "Last seen" is stored per account, not per device: on a phone shared by
/// siblings, or by a parent and child, one account opening Announcements
/// used to clear the dot for everyone else's older unread items. Watching
/// the user id also rebuilds the notifier when the account changes.
String _perUser(String key, Ref ref) =>
    badgeKeyFor(key, ref.watch(authProvider.select((s) => s.userId)));

/// The stored key for [key] as seen by [userId] (the bare key when signed out).
String badgeKeyFor(String key, int? userId) =>
    userId == null ? key : '$key:$userId';

// ─── Helpers ──────────────────────────────────────────────────────────────────

/// Whether a broadcast should count as new for [viewerId]. A sender has
/// already read their own message, so it never lights their badge (#9).
bool isUnseenBroadcast({
  required DateTime createdAt,
  required int senderId,
  required int? viewerId,
  required DateTime? lastSeen,
}) =>
    senderId != viewerId && (lastSeen == null || createdAt.isAfter(lastSeen));

/// Whether a teacher's Grades dot should show: a student has finished one of
/// their online tests since [lastSeen]. Marks the teacher typed in themselves
/// (offline or manual) aren't news to them, but used to light the dot the
/// moment they saved (2026-12-10).
bool hasNewStudentResults(
  Iterable<({String gradeType, DateTime createdAt})> grades,
  DateTime? lastSeen,
) =>
    grades.any((g) =>
        g.gradeType == 'online' &&
        (lastSeen == null || g.createdAt.isAfter(lastSeen)));
