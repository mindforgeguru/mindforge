// A test can have at most 60 questions (user decision 2026-12-18: a real
// 100-question paper took the AI too long and was lost). The form stops there
// instead of letting the server refuse it.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/test_screen.dart';

void main() {
  testWidgets('the form stops adding questions at 60', (tester) async {
    // Wide, as the test font is far wider than the app's.
    tester.view.physicalSize = const Size(900, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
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
          GoRoute(path: '/', builder: (_, __) => const TeacherTestScreen()),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));
    await tester.tap(find.text('Generate Online Test'));
    await tester.pump();
    expect(find.text('0 of 60'), findsOneWidget);

    Finder more(int row) => find.widgetWithIcon(IconButton, Icons.add_circle_outline).at(row);
    bool canAdd(int row) => tester.widget<IconButton>(more(row)).onPressed != null;

    for (var i = 0; i < 50; i++) {
      await tester.tap(more(0));
      await tester.pump();
    }
    expect(canAdd(0), isFalse, reason: '50 of one type is the most');
    expect(canAdd(1), isTrue);
    for (var i = 0; i < 10; i++) {
      await tester.tap(more(1));
      await tester.pump();
    }
    expect(find.text('60 is the most per test'), findsOneWidget);
    expect([for (var r = 0; r < 4; r++) canAdd(r)], everyElement(isFalse));

    await tester.tap(find.widgetWithIcon(IconButton, Icons.remove_circle_outline).first);
    await tester.pump();
    expect(find.text('59 of 60'), findsOneWidget);
    expect(canAdd(1), isTrue);
    expect(tester.takeException(), isNull);
  });
}
