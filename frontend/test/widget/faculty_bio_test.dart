// A teacher with no bio was shown to students and parents as "Dedicated
// educator committed to student excellence." as if they had written it
// (iPhone SE, 2026-12-12). No bio now means no bio line.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/parent/providers/parent_provider.dart';
import 'package:mindforge/features/parent/screens/faculty_screen.dart';
import 'package:mindforge/features/student/providers/student_provider.dart';
import 'package:mindforge/features/student/screens/faculty_screen.dart';

const _faculty = [
  {'id': 1, 'username': 'no_bio_teacher', 'subjects': ['Physics'], 'bio': null},
  {'id': 2, 'username': 'bio_teacher', 'subjects': ['Chemistry'], 'bio': '  Loves labs.  '},
];

Future<void> _pump(WidgetTester tester, Widget screen, Size size) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  await tester.pumpWidget(ProviderScope(
    overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      facultyProvider.overrideWith((ref) async => _faculty),
      parentFacultyProvider.overrideWith((ref) async => _faculty),
    ],
    child: MaterialApp.router(
      routerConfig:
          GoRouter(routes: [GoRoute(path: '/', builder: (_, __) => screen)]),
    ),
  ));
  await tester.pump(const Duration(milliseconds: 500));
}

void main() {
  for (final (name, screen) in [
    ('student', const StudentFacultyScreen()),
    ('parent', const ParentFacultyScreen()),
  ]) {
    for (final size in [const Size(375, 667), const Size(1440, 900)]) {
      testWidgets('$name faculty at ${size.width.toInt()}px shows only real bios',
          (tester) async {
        await _pump(tester, screen, size);
        expect(find.text('no_bio_teacher'), findsOneWidget);
        expect(find.textContaining('Dedicated educator'), findsNothing);
        expect(find.textContaining('Loves labs.'), findsOneWidget);
      });
    }
  }
}
