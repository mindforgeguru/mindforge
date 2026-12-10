// The teacher's "new results" dot (2026-12-10): on phones it sat on Tests
// (the sidebar puts it on Grades) and lit up for marks the teacher had just
// typed in themselves.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/models/grade.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/widgets/badge_dot.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/widgets/teacher_bottom_nav.dart';

GradeModel _grade(String type, DateTime at) => GradeModel(
      id: 1,
      studentId: 2,
      subject: 'Biology',
      chapter: 'QA',
      marksObtained: 20,
      maxMarks: 25,
      percentage: 80,
      gradeType: type,
      createdAt: at,
    );

Future<void> _pump(WidgetTester tester, List<GradeModel> grades) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  await tester.pumpWidget(ProviderScope(
    overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      teacherGradesProvider.overrideWith((ref, _) async => grades),
    ],
    child: MaterialApp.router(
      routerConfig: GoRouter(routes: [
        GoRoute(
          path: '/',
          builder: (_, __) =>
              const Scaffold(bottomNavigationBar: TeacherBottomNav()),
        ),
      ]),
    ),
  ));
  await tester.pumpAndSettle();
}

/// Whether the nav item labelled [label] shows the red dot.
bool _dotOn(WidgetTester tester, String label) {
  final item = find.ancestor(
      of: find.text(label), matching: find.byType(GestureDetector)).first;
  final dot = find.descendant(of: item, matching: find.byType(BadgeDot));
  return tester.widget<BadgeDot>(dot).show;
}

void main() {
  final now = DateTime.now();

  group('hasNewStudentResults', () {
    ({String gradeType, DateTime createdAt}) g(String t, DateTime at) =>
        (gradeType: t, createdAt: at);

    test('a student finishing an online test is new', () {
      expect(hasNewStudentResults([g('online', now)], null), isTrue);
      expect(
          hasNewStudentResults(
              [g('online', now)], now.subtract(const Duration(minutes: 1))),
          isTrue);
    });
    test('marks the teacher typed in are not', () {
      expect(hasNewStudentResults([g('offline', now), g('manual', now)], null),
          isFalse);
    });
    test('nothing since last seen is not', () {
      expect(
          hasNewStudentResults([g('online', now)],
              now.add(const Duration(minutes: 1))),
          isFalse);
      expect(hasNewStudentResults(const [], null), isFalse);
    });
  });

  testWidgets('a new online result lights Grades, not Tests', (tester) async {
    await _pump(tester, [_grade('online', now)]);
    expect(_dotOn(tester, 'Grades'), isTrue);
    expect(_dotOn(tester, 'Tests'), isFalse);
  });

  testWidgets('saving offline marks lights nothing', (tester) async {
    await _pump(tester, [_grade('offline', now)]);
    expect(_dotOn(tester, 'Grades'), isFalse);
    expect(_dotOn(tester, 'Tests'), isFalse);
  });
}
