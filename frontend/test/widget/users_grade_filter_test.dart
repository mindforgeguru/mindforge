// The admin's Users › Active Users grade filter listed Grades 8, 9 and 10 at
// a school teaching only 9 and 10 (iPhone SE, 2026-12-12). It now lists the
// school's grades, as the other grade pickers do since round 25.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/admin/providers/admin_provider.dart';
import 'package:mindforge/features/admin/screens/users_screen.dart';

void main() {
  testWidgets('the Users grade filter offers only the school\'s grades',
      (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();

    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        schoolGradesProvider.overrideWithValue(const [9, 10]),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        pendingUsersProvider.overrideWith((ref) async => []),
        allUsersProvider.overrideWith((ref, p) async => []),
      ],
      child: MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(path: '/', builder: (_, __) => const AdminUsersScreen()),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));
    await tester.tap(find.text('Active Users'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('All Grades'));
    await tester.pumpAndSettle();

    expect(find.text('Grade 9'), findsWidgets);
    expect(find.text('Grade 10'), findsWidgets);
    expect(find.text('Grade 8'), findsNothing);
  });
}
