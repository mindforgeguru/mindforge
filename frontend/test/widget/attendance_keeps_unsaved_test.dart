import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/attendance.dart';
import 'package:mindforge/core/models/user.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/attendance_screen.dart';
import 'package:mindforge/core/widgets/squash_switch.dart';

class _Api extends Fake implements ApiClient {
  Completer<void>? reply;
  List<dynamic>? sent;

  @override
  void Function([String? reason])? onUnauthorized;

  @override
  Future<List<dynamic>> markAttendance(Map<String, dynamic> payload) async {
    sent = payload['records'] as List<dynamic>;
    await reply?.future;
    return [];
  }
}

final _records = StateProvider<List<AttendanceModel>>((ref) => []);

AttendanceModel _row(int student, int period, String status) => AttendanceModel(
    id: student * 10 + period,
    studentId: student,
    grade: 9,
    period: period,
    date: DateTime(2026, 12, 19),
    status: status,
    createdAt: DateTime(2026, 12, 19));

Future<(_Api, ProviderContainer)> _open(WidgetTester tester) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  final api = _Api();
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(560, 1400);
  addTearDown(tester.view.reset);
  final container = ProviderContainer(overrides: [
    apiClientProvider.overrideWithValue(api),
    sharedPreferencesProvider.overrideWithValue(prefs),
    currentSchoolLogoProvider.overrideWith((ref) async => null),
    schoolGradesProvider.overrideWithValue(const [9]),
    teacherTimetableConfigProvider.overrideWith((ref) async => null),
    periodStudentsProvider.overrideWith((ref, k) async => [
          for (final (id, name) in [(1, 'aarav'), (2, 'diya')])
            UserModel.fromJson({
              'id': id,
              'username': name,
              'role': 'student',
              'is_active': true,
              'is_approved': true,
              'created_at': '2026-04-01T00:00:00Z',
            }),
        ]),
    teacherAttendanceProvider
        .overrideWith((ref, k) async => ref.watch(_records)),
  ]);
  addTearDown(container.dispose);
  await tester.pumpWidget(UncontrolledProviderScope(
    container: container,
    child: MaterialApp.router(
      theme: AppTheme.lightTheme,
      routerConfig: GoRouter(initialLocation: '/teacher/attendance', routes: [
        GoRoute(
            path: '/teacher/attendance',
            builder: (_, __) => const TeacherAttendanceScreen()),
      ]),
    ),
  ));
  await tester.pumpAndSettle();
  return (api, container);
}

List<bool> _present(WidgetTester tester) =>
    tester.widgetList<SquashSwitch>(find.byType(SquashSwitch)).map((s) => s.value).toList();

void main() {
  // QA 2026-12-19: a colleague submitting any class reset these to Present.
  testWidgets("another teacher's submit keeps marks not submitted yet",
      (tester) async {
    final (_, container) = await _open(tester);
    await tester.tap(find.byType(SquashSwitch).at(0));
    await tester.pumpAndSettle();
    expect(_present(tester), [false, true]);

    // Period 3, by someone else: both present.
    container.read(_records.notifier).state = [
      _row(1, 3, 'present'),
      _row(2, 3, 'present'),
    ];
    await tester.pumpAndSettle();
    expect(_present(tester), [false, true]);

    // This very period, by someone else: diya is absent. Both are kept.
    container.read(_records.notifier).state = [
      _row(1, 1, 'present'),
      _row(2, 1, 'absent'),
    ];
    await tester.pumpAndSettle();
    expect(_present(tester), [false, false]);
  });

  testWidgets('with nothing unsaved, the list follows the server',
      (tester) async {
    final (_, container) = await _open(tester);
    container.read(_records.notifier).state = [
      _row(1, 1, 'absent'),
      _row(2, 1, 'present'),
    ];
    await tester.pumpAndSettle();
    expect(_present(tester), [false, true]);
  });

  // A change made during the save was counted as saved, then lost.
  testWidgets("marks can't change while they are being submitted",
      (tester) async {
    final (api, _) = await _open(tester);
    api.reply = Completer<void>();
    await tester.tap(find.byType(SquashSwitch).at(0));
    await tester.pump();
    await tester.tap(find.text('Submit Attendance'));
    await tester.pump();
    await tester.tap(find.byType(SquashSwitch).at(1), warnIfMissed: false);
    await tester.pump();
    expect(_present(tester), [false, true]);
    expect(api.sent!.map((r) => r['status']), ['absent', 'present']);
    api.reply!.complete();
    await tester.pumpAndSettle();
  });
}
