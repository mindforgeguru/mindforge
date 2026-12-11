// Assign Homework started on the first subject in the app, "Mathematics",
// whatever the teacher teaches (iPhone SE, 2026-12-11): a Physics and
// Chemistry teacher typed a title, tapped Assign, and posted Mathematics
// homework. The subject now starts empty and must be chosen.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/homework_screen.dart';

void main() {
  testWidgets('Assign Homework needs a subject picked', (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();

    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        teacherHomeworkProvider.overrideWith((ref, grade) async => []),
        schoolGradesProvider.overrideWithValue(const [8, 9]),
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

    await tester.tap(find.text('Assign Homework'));
    await tester.pumpAndSettle();

    // No subject is filled in for the teacher.
    final dialog = find.byType(AlertDialog);
    expect(find.descendant(of: dialog, matching: find.text('Mathematics')),
        findsNothing);
    expect(find.text('Select Subject'), findsOneWidget);

    // A title alone isn't enough: Assign asks for the subject and stays open.
    await tester.enterText(
        find.widgetWithText(TextFormField, 'Title'), 'Pressure worksheet');
    await tester.tap(find.text('Assign'));
    await tester.pump();
    expect(find.text('Choose a subject'), findsOneWidget);
    expect(dialog, findsOneWidget);

    // Picking one clears the error.
    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Physics').hitTestable().last);
    await tester.pumpAndSettle();
    expect(find.descendant(of: dialog, matching: find.text('Physics')),
        findsOneWidget);
    expect(find.text('Choose a subject'), findsNothing);
  });
}
