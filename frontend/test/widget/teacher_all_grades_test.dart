// Teacher Grades > All Grades was empty on phones (2026-12-10). The list was
// copied in by a listener that only fires when the query changes, and the
// bottom bar's badge keeps that same query loaded, so opening the screen
// changed nothing and it said "No grade records found."
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/models/grade.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/grade_screen.dart';

void main() {
  testWidgets('grades already loaded elsewhere still show', (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final grade = GradeModel(
      id: 1,
      studentId: 2,
      subject: 'Biology',
      chapter: 'QA SE marks',
      marksObtained: 20,
      maxMarks: 25,
      percentage: 80,
      gradeType: 'offline',
      createdAt: DateTime.now(),
    );
    final container = ProviderContainer(overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      teacherGradesProvider.overrideWith((ref, _) async => [grade]),
      schoolGradesProvider.overrideWithValue(const [8, 9, 10]),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
    ]);
    addTearDown(container.dispose);
    // What the bottom bar does before the teacher ever opens Grades.
    final keepAlive =
        container.listen(teacherGradesProvider((null, null)), (_, __) {});
    addTearDown(keepAlive.close);
    await container.read(teacherGradesProvider((null, null)).future);

    await tester.pumpWidget(UncontrolledProviderScope(
      container: container,
      child: MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(path: '/', builder: (_, __) => const TeacherGradeScreen()),
        ]),
      ),
    ));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));

    expect(find.text('No grade records found.'), findsNothing);
    expect(find.textContaining('QA SE marks'), findsWidgets);
  });
}
