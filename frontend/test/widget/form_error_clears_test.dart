// A form's "Required" errors stayed on screen after the field was filled in
// (iPhone SE, 2026-12-11): Send Broadcast showed red "Required" under a typed
// title and message until Send was tapped again. No form in the app re-checked
// a field after a failed submit. Now, once a submit has failed, each field
// re-checks as it is edited.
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
import 'package:mindforge/features/teacher/screens/broadcast_screen.dart';

void main() {
  testWidgets('Send Broadcast: an error clears once the field is filled',
      (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();

    await tester.pumpWidget(ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        teacherBroadcastsProvider.overrideWith((ref) async => []),
        schoolGradesProvider.overrideWithValue(const [8, 9]),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
      ],
      child: MaterialApp.router(
        routerConfig: GoRouter(routes: [
          GoRoute(
              path: '/', builder: (_, __) => const TeacherBroadcastScreen()),
        ]),
      ),
    ));
    await tester.pump(const Duration(milliseconds: 500));

    await tester.tap(find.text('Send New Broadcast'));
    await tester.pumpAndSettle();

    // No errors before the first Send.
    await tester.enterText(find.widgetWithText(TextFormField, 'Title'), 'P');
    await tester.pump();
    expect(find.text('Required'), findsNothing);
    await tester.enterText(find.widgetWithText(TextFormField, 'Title'), '');
    await tester.pump();
    expect(find.text('Required'), findsNothing);

    // An empty Send flags both fields.
    await tester.tap(find.text('Send'));
    await tester.pump();
    expect(find.text('Required'), findsNWidgets(2));

    // Filling one in clears its error at once; the other stays.
    await tester.enterText(
        find.widgetWithText(TextFormField, 'Title'), 'Parent meeting');
    await tester.pump();
    expect(find.text('Required'), findsOneWidget);

    await tester.enterText(
        find.widgetWithText(TextFormField, 'Message'), 'Monday 4 pm.');
    await tester.pump();
    expect(find.text('Required'), findsNothing);
  });

  test('every form re-checks its fields after a failed submit', () {
    const files = [
      'lib/features/student/screens/profile_screen.dart',
      'lib/features/parent/screens/profile_screen.dart',
      'lib/features/teacher/screens/profile_screen.dart',
      'lib/features/teacher/screens/homework_screen.dart',
      'lib/features/teacher/screens/broadcast_screen.dart',
    ];
    for (final f in files) {
      final src = File(f).readAsStringSync();
      expect(src, contains('setState(() => _showErrors = true);'),
          reason: f);
      expect(src, contains('? AutovalidateMode.onUserInteraction'),
          reason: f);
    }
    // And no other form was added without it.
    final forms = Directory('lib')
        .listSync(recursive: true)
        .whereType<File>()
        .where((f) => f.path.endsWith('.dart'))
        .where((f) => RegExp(r'\bForm\(\s*\n?\s*key:')
            .hasMatch(f.readAsStringSync()))
        .map((f) => f.path)
        .toSet();
    expect(forms, files.toSet());
  });
}
