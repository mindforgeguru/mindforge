// Enter Offline Marks with no offline tests said only "No offline tests for
// Grade 9 yet." (iPhone SE, 2026-12-12); nothing said they are made in
// Tests › Offline Tests. It now says so, with a button that opens that tab.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/grade_screen.dart';
import 'package:mindforge/features/teacher/screens/test_screen.dart';

void main() {
  testWidgets('the empty offline-marks screen leads to Offline Tests',
      (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final opened = <bool>[];

    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        schoolGradesProvider.overrideWithValue(const [9, 10]),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        teacherGradesProvider.overrideWith((ref, p) async => []),
        teacherOfflineTestsProvider.overrideWith((ref, g) async => []),
      ],
      child: MaterialApp.router(
        routerConfig: GoRouter(initialLocation: '/teacher/grades', routes: [
          GoRoute(path: '/teacher/grades', builder: (_, __) => const TeacherGradeScreen()),
          GoRoute(
              path: '/teacher/tests',
              builder: (_, s) {
                opened.add(s.uri.queryParameters['tab'] == 'offline');
                return const Scaffold(body: Text('tests page'));
              }),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));
    await tester.tap(find.text('Enter Offline Marks'));
    await tester.pumpAndSettle();

    expect(find.text('No offline tests for Grade 9 yet.'), findsOneWidget);
    expect(find.textContaining('Tests › Offline Tests'), findsOneWidget);
    await tester.tap(find.text('Go to Offline Tests'));
    await tester.pumpAndSettle();
    expect(opened, [true]);
  });

  testWidgets('Tests can open on its Offline Tests tab', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        schoolGradesProvider.overrideWithValue(const [9, 10]),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        teacherTestsProvider.overrideWith((ref, p) async => []),
      ],
      child: MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(
              path: '/',
              builder: (_, __) => const TeacherTestScreen(startOnOffline: true)),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text('Generate Offline Test'), findsOneWidget);
  });
}
