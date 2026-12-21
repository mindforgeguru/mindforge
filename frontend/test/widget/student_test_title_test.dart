// A student's test card cut the title to one line: "General knowledge check
// before the winter …" (QA 2026-12-21). It now wraps to two.
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/models/test.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/student/providers/student_provider.dart';
import 'package:mindforge/features/student/screens/test_screen.dart';

const _title = 'General knowledge check before the winter break';

void main() {
  testWidgets('a long test title wraps onto a second line on a phone', (tester) async {
    tester.view.physicalSize = const Size(375, 812);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final test = TestModel.fromJson({
      'id': 1, 'title': _title, 'teacher_id': 2, 'grade': 9,
      'subject': 'Social Science', 'test_type': 'online', 'total_marks': 8,
      'time_limit_minutes': 20, 'is_published': true,
      'created_at': '2026-12-21T00:00:00Z',
      'expires_at': DateTime.now().add(const Duration(days: 2)).toUtc().toIso8601String(),
    });
    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        pendingTestsProvider.overrideWith((ref) async => [test]),
        offlineTestsProvider.overrideWith((ref) async => []),
        completedTestsProvider.overrideWith((ref) async => []),
      ],
      child: MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(path: '/', builder: (_, __) => const StudentTestScreen()),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));
    // The test font is far wider than the app's, so check the title wraps
    // onto a second line, which the old card never did.
    final title = tester.renderObject<RenderParagraph>(find.text(_title));
    final oneLine = title.text.style!.fontSize! * 1.5;
    expect(title.size.height, greaterThan(oneLine));
  });
}
