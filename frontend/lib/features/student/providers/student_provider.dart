import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/api/api_client.dart';
import '../../../core/models/attendance.dart';
import '../../../core/models/grade.dart';
import '../../../core/models/homework.dart';
import '../../../core/models/test.dart';
import '../../../core/models/timetable.dart';

final studentAttendanceProvider =
    FutureProvider<List<AttendanceModel>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await fetchAllPages(
      (skip, limit) => api.getStudentAttendance(skip: skip, limit: limit));
  return raw
      .map((e) => AttendanceModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

final studentAttendanceSummaryProvider =
    FutureProvider<AttendanceSummaryModel>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentAttendanceSummary();
  return AttendanceSummaryModel.fromJson(raw);
});

final studentPresentationsProvider =
    FutureProvider<List<Map<String, dynamic>>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentPresentations();
  return raw.cast<Map<String, dynamic>>();
});

final facultyProvider =
    FutureProvider<List<Map<String, dynamic>>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getFaculty();
  return raw.cast<Map<String, dynamic>>();
});

final classAttendanceLeaderboardProvider =
    FutureProvider<List<Map<String, dynamic>>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getClassAttendanceLeaderboard(limit: 7);
  return raw.cast<Map<String, dynamic>>();
});

final studentTimetableProvider =
    FutureProvider.family<List<TimetableSlotModel>, String>(
        (ref, date) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentTimetable(date: date);
  return raw
      .map((e) => TimetableSlotModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

/// Fetches the student's profile (grade + parent_username) from the backend.
final studentProfileProvider =
    FutureProvider<Map<String, dynamic>>((ref) async {
  final api = ref.watch(apiClientProvider);
  return api.getStudentProfile();
});

/// The student's grade, from their profile. Not from attendance: a student
/// nobody has marked yet has no attendance to read it from.
final studentGradeProvider = FutureProvider<int?>((ref) async {
  final profile = await ref.watch(studentProfileProvider.future);
  return profile['grade'] as int?;
});

final studentGradesProvider =
    FutureProvider.family<List<GradeModel>, String?>(
        (ref, subject) async {
  final api = ref.watch(apiClientProvider);
  final raw = await fetchAllPages((skip, limit) => api.getStudentGrades(subject: subject, skip: skip, limit: limit));
  return raw
      .map((e) => GradeModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

final studentOnlineGradesProvider =
    FutureProvider.family<List<GradeModel>, String?>(
        (ref, subject) async {
  final api = ref.watch(apiClientProvider);
  final raw = await fetchAllPages((skip, limit) => api.getStudentGrades(subject: subject, gradeType: 'online', skip: skip, limit: limit));
  return raw
      .map((e) => GradeModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

final studentOfflineGradesProvider =
    FutureProvider.family<List<GradeModel>, String?>(
        (ref, subject) async {
  final api = ref.watch(apiClientProvider);
  final raw =
      await fetchAllPages((skip, limit) => api.getStudentGrades(subject: subject, gradeType: 'offline', skip: skip, limit: limit));
  return raw
      .map((e) => GradeModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

final pendingTestsProvider =
    FutureProvider.autoDispose<List<TestModel>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getPendingTests();
  return raw.map((e) => TestModel.fromJson(e as Map<String, dynamic>)).toList();
});

final offlineTestsProvider =
    FutureProvider.autoDispose<List<TestModel>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentOfflineTests();
  return raw.map((e) => TestModel.fromJson(e as Map<String, dynamic>)).toList();
});

final completedTestsProvider =
    FutureProvider.autoDispose<List<TestModel>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentCompletedTests();
  return raw.map((e) => TestModel.fromJson(e as Map<String, dynamic>)).toList();
});

// Fetched again on each opening: a review first seen while the test was open
// kept saying "Correct answers appear when the test closes" long after it had
// closed, until the student pulled to refresh (QA 2026-12-18).
final testReviewProvider =
    FutureProvider.autoDispose.family<Map<String, dynamic>, int>(
        (ref, testId) async {
  final api = ref.watch(apiClientProvider);
  return api.getTestReview(testId);
});

// ── Homework ───────────────────────────────────────────────────────────────

final studentHomeworkProvider =
    FutureProvider<List<HomeworkModel>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentHomework();
  return raw
      .map((e) => HomeworkModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

/// Map of homework_id → completed for the current student. Homework not
/// present in the map means the teacher hasn't recorded a status yet.
final studentHomeworkCompletionsProvider =
    FutureProvider<Map<int, StudentHomeworkCompletion>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentHomeworkCompletions();
  return {
    for (final e in raw)
      (e['homework_id'] as int):
          StudentHomeworkCompletion.fromJson(e as Map<String, dynamic>),
  };
});

// ── Fees ───────────────────────────────────────────────────────────────────

final studentFeesProvider =
    FutureProvider<Map<String, dynamic>>((ref) async {
  final api = ref.watch(apiClientProvider);
  return api.getStudentFees();
});

// ── Broadcasts ─────────────────────────────────────────────────────────────

final studentBroadcastsProvider =
    FutureProvider<List<BroadcastModel>>((ref) async {
  final api = ref.watch(apiClientProvider);
  final raw = await api.getStudentBroadcasts();
  return raw
      .map((e) => BroadcastModel.fromJson(e as Map<String, dynamic>))
      .toList();
});

// ── Dashboard Summary ──────────────────────────────────────────────────────

final studentDashboardSummaryProvider =
    FutureProvider.family<Map<String, dynamic>, String>(
        (ref, date) async {
  final api = ref.watch(apiClientProvider);
  // Dart-level timeout prevents infinite hangs when Dio's receiveTimeout
  // is not reliably enforced (e.g. Railway cold starts, cellular reconnect).
  return api.getStudentDashboardSummary(date: date)
      .timeout(const Duration(seconds: 45));
});
