// Teacher and admin screens started on Grade 8 whatever the school teaches
// (iPhone SE, 2026-12-11): at a school with only Grades 9 and 10, Attendance
// opened on "Grade 8" with "No active students found in this grade." They now
// start on the school's first grade.
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/core/models/timetable.dart';
import 'package:mindforge/features/teacher/screens/homework_screen.dart';

void main() {
  test('startingGrade', () {
    expect(startingGrade(const [9, 10], null), 9);
    expect(startingGrade(const [9, 10], 10), 10);
    expect(startingGrade(const [9, 10], 8), 9);
    expect(startingGrade(const [8, 9, 10], null), 8);
  });

  testWidgets('Homework opens on Grade 9 at a 9-and-10 school',
      (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final asked = <int?>[];

    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        teacherHomeworkProvider.overrideWith((ref, grade) async {
          asked.add(grade);
          return [];
        }),
        schoolGradesProvider.overrideWithValue(const [9, 10]),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
      ],
      child: MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(
              path: '/', builder: (_, __) => const TeacherHomeworkScreen()),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));

    expect(find.text('Grade 8'), findsNothing);
    expect(find.text('Grade 9'), findsOneWidget);
    expect(asked, isNot(contains(8)));
    expect(asked, contains(9));
  });

  // QA 2026-12-21: a Grade 9 teacher opened Homework, from her Grade 9
  // workflow row, on Grade 8: "No homework assigned yet".
  testWidgets("Homework opens on the teacher's own grade", (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final asked = <int?>[];
    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        teacherHomeworkProvider.overrideWith((ref, grade) async {
          asked.add(grade);
          return [];
        }),
        schoolGradesProvider.overrideWithValue(const [8, 9, 10]),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        myTimetableProvider.overrideWith((ref) async => const [
              TimetableSlotModel(
                  id: 1,
                  grade: 9,
                  slotDate: '2026-04-06',
                  periodNumber: 1,
                  isHoliday: false),
            ]),
      ],
      child: MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(
              path: '/', builder: (_, __) => const TeacherHomeworkScreen()),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));
    expect(asked.last, 9);
  });

  test('no screen hard-codes Grade 8 as its starting grade', () {
    final offenders = <String>[];
    final pattern = RegExp(r'(Grade|_grade|_newGrade|_createGrade)\w*\s*=\s*8;',
        caseSensitive: false);
    for (final f in Directory('lib').listSync(recursive: true)) {
      if (f is! File || !f.path.endsWith('.dart')) continue;
      // Sign-up already falls back to the school's first grade.
      if (f.path.endsWith('login_screen.dart')) continue;
      final lines = f.readAsLinesSync();
      for (var i = 0; i < lines.length; i++) {
        if (pattern.hasMatch(lines[i])) offenders.add('${f.path}:${i + 1}');
      }
    }
    expect(offenders, isEmpty);
  });
}
