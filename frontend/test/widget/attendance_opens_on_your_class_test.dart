// Attendance opened on the school's first grade and period 1, so a Grade 9
// teacher got "No students to mark" and picked her class by hand every time
// (QA 2026-12-21). It now opens on her class.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/timetable.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/core/utils/school_time.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/attendance_screen.dart';
import 'package:mindforge/features/teacher/utils/your_class.dart';

class _Api extends Fake implements ApiClient {
  @override
  void Function([String? reason])? onUnauthorized;
}

TimetableSlotModel _slot(String day, int grade, int period, String? start,
        {bool holiday = false}) =>
    TimetableSlotModel(
        id: period,
        grade: grade,
        slotDate: day,
        periodNumber: period,
        startTime: start,
        isHoliday: holiday);

void main() {
  final now = DateTime(2026, 12, 21, 11, 20);
  const day = '2026-12-21';
  final mine = [
    _slot(day, 9, 5, '13:00'),
    _slot(day, 9, 1, '09:00'),
    _slot(day, 10, 3, '11:00'),
    _slot('2026-12-22', 8, 2, '10:00'),
  ];

  test('the period on now', () {
    expect(yourPeriodNow(mine, now), (grade: 10, period: 3));
  });

  test('between classes: the latest one already started', () {
    expect(yourPeriodNow(mine, DateTime(2026, 12, 21, 12, 30)),
        (grade: 10, period: 3));
    expect(yourPeriodNow(mine, DateTime(2026, 12, 21, 16, 0)),
        (grade: 9, period: 5));
  });

  test('before the first class: the first one', () {
    expect(yourPeriodNow(mine, DateTime(2026, 12, 21, 7, 0)),
        (grade: 9, period: 1));
  });

  test('no class today, or only a holiday: none', () {
    expect(yourPeriodNow(mine, DateTime(2026, 12, 23, 10)), isNull);
    expect(yourPeriodNow([_slot(day, 9, 1, '09:00', holiday: true)], now),
        isNull);
  });

  testWidgets('the screen opens on her class, not the first grade',
      (tester) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final asked = <({int grade, String date, int period})>[];
    final today = DateFormat('yyyy-MM-dd').format(schoolNow());
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(560, 1400);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(_Api()),
        sharedPreferencesProvider.overrideWithValue(prefs),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        schoolGradesProvider.overrideWithValue(const [8, 9, 10]),
        teacherTimetableConfigProvider.overrideWith((ref) async => null),
        // Her only class today, started at midnight so it has always begun.
        myTimetableProvider
            .overrideWith((ref) async => [_slot(today, 9, 4, '00:00')]),
        periodStudentsProvider.overrideWith((ref, k) async {
          asked.add(k);
          return [];
        }),
        teacherAttendanceProvider.overrideWith((ref, k) async => []),
      ],
      child: MaterialApp.router(
        theme: AppTheme.lightTheme,
        routerConfig: GoRouter(routes: [
          GoRoute(
              path: '/',
              builder: (_, __) => const TeacherAttendanceScreen()),
        ]),
      ),
    ));
    await tester.pumpAndSettle();
    expect(asked.last.grade, 9);
    expect(asked.last.period, 4);
    expect(find.text('Grade 9'), findsWidgets);
    expect(find.text('P4'), findsWidgets);
  });

  test('her grade: today\'s class, else the one she teaches most', () {
    expect(yourGrade(mine, now), 10); // P3 of Grade 10 is on now
    final noClassToday = DateTime(2026, 12, 23, 10);
    expect(yourGrade(mine, noClassToday), 9); // 2 periods of 9, 1 each else
    expect(yourGrade(const [], now), isNull);
  });
}
