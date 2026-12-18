import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/grade.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/student/providers/student_provider.dart';
import 'package:mindforge/features/student/screens/grade_screen.dart';

// On an iPad held sideways (1024 px) the three Grades columns were so narrow
// that "Class Low" ran out of its card and "Online" was stacked one letter per
// line (QA 2026-12-18). An overflow is a reported error in a widget test.

class _FakeApiClient extends Fake implements ApiClient {
  @override
  void Function([String? reason])? onUnauthorized;
}

final _grade = GradeModel.fromJson({
  'id': 1, 'student_id': 1, 'teacher_id': 2, 'subject': 'Mathematics',
  'chapter': 'Test: Maths', 'test_id': 7, 'marks_obtained': 5.0,
  'max_marks': 8.0, 'percentage': 62.5, 'grade_type': 'online',
  'created_at': '2026-12-18T10:00:00Z', 'class_high': 62.5, 'class_low': 62.5,
});

Future<void> _pump(WidgetTester tester, double width) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = Size(width, 768);
  addTearDown(tester.view.reset);
  final router = GoRouter(initialLocation: '/student/grades', routes: [
    GoRoute(
      path: '/student',
      builder: (_, __) => const Scaffold(body: Text('Home page')),
      routes: [
        GoRoute(path: 'grades', builder: (_, __) => const StudentGradeScreen()),
        GoRoute(
          path: 'tests/:id/review',
          builder: (_, __) =>
              Scaffold(appBar: AppBar(), body: const Text('Review page')),
        ),
      ],
    ),
  ]);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      apiClientProvider.overrideWithValue(_FakeApiClient()),
      sharedPreferencesProvider.overrideWithValue(prefs),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      studentOnlineGradesProvider.overrideWith((ref, s) async => [_grade]),
      studentOfflineGradesProvider.overrideWith((ref, s) async => []),
      pendingTestsProvider.overrideWith((ref) async => []),
      offlineTestsProvider.overrideWith((ref) async => []),
    ],
    child: MaterialApp.router(theme: AppTheme.lightTheme, routerConfig: router),
  ));
  await tester.pumpAndSettle();
}

void main() {
  for (final width in [390.0, 900.0, 1024.0, 1320.0, 1440.0]) {
    testWidgets('grades fit at ${width.toInt()} px', (tester) async {
      await _pump(tester, width);
      expect(find.textContaining('Class Low'), findsOneWidget);
      if (width < 1320) {
        await tester.tap(find.text('Analysis'));
        await tester.pumpAndSettle();
      }
      final online = tester.getSize(find.text('Online'));
      expect(online.width, greaterThan(online.height));
    });
  }

  testWidgets('back from a review returns to the grades', (tester) async {
    await _pump(tester, 1024);
    await tester.tap(find.text('Mathematics').last);
    await tester.pumpAndSettle();
    expect(find.text('Review page'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('Home page'), findsNothing);
    expect(find.textContaining('Class Low'), findsOneWidget);
  });
}
