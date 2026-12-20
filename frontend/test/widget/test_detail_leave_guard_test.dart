// Question edits and a class's typed marks live only on this page until Save.
// Back, and the marks even a tab switch, threw them away (QA 2026-12-20).
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/test.dart';
import 'package:mindforge/core/models/user.dart';
import 'package:mindforge/core/utils/unsaved_guard.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/test_detail_screen.dart';

TestModel _test(String type) => TestModel.fromJson({
      'id': 5,
      'teacher_id': 1,
      'title': 'Algebra',
      'grade': 9,
      'subject': 'Mathematics',
      'test_type': type,
      'questions': [
        {'id': 1, 'type': 'vsa', 'question': 'What is x?', 'answer': '4', 'marks': 2},
      ],
      'total_marks': 2,
      'time_limit_minutes': 30,
      'is_published': false,
      'can_manage': true,
      'created_at': '2026-12-20T10:00:00Z',
    });

Future<void> _open(WidgetTester tester, String type) async {
  tester.view.physicalSize = const Size(1000, 1600);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      studentsForTestProvider.overrideWith((ref, key) async => [
            UserModel.fromJson({
              'id': 31,
              'username': 'asha',
              'role': 'student',
              'is_active': true,
              'is_approved': true,
              'created_at': '2026-04-01T10:00:00Z',
            }),
          ]),
      testGradesProvider.overrideWith((ref, id) async => []),
    ],
    child: MaterialApp(
      home: Builder(
        builder: (context) => TextButton(
          onPressed: () => Navigator.push(
              context,
              MaterialPageRoute<void>(
                  builder: (_) => TestDetailScreen(test: _test(type)))),
          child: const Text('open'),
        ),
      ),
    ),
  ));
  await tester.tap(find.text('open'));
  await tester.pumpAndSettle();
}

Finder _markField() =>
    find.descendant(of: find.byType(ListView), matching: find.byType(TextField));

void main() {
  testWidgets('typed marks survive a tab switch, and Back asks', (tester) async {
    await _open(tester, 'offline');
    await tester.tap(find.text('Grades'));
    await tester.pumpAndSettle();
    await tester.enterText(_markField(), '1.5');
    await tester.pump();

    await tester.tap(find.text('Preview & Edit'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Grades'));
    await tester.pumpAndSettle();
    expect(find.text('1.5'), findsOneWidget);

    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Discard changes?'), findsOneWidget);
    await tester.tap(find.text('Keep editing'));
    await tester.pumpAndSettle();
    expect(find.text('1.5'), findsOneWidget);
  });

  testWidgets('an edited question asks before Back; an untouched test does not',
      (tester) async {
    await _open(tester, 'online');
    await tester.tap(find.byIcon(Icons.edit_outlined).first);
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'What is x?'), '');
    await tester.tap(find.widgetWithText(ElevatedButton, 'Save'));
    await tester.pumpAndSettle();
    expect(find.text("The question can't be empty."), findsOneWidget);

    await tester.enterText(
        find.widgetWithText(TextField, 'Question Text'), 'Find y.');
    await tester.tap(find.widgetWithText(ElevatedButton, 'Save'));
    await tester.pumpAndSettle();
    expect(find.text('Find y.'), findsOneWidget);

    // The closed pop-up took the page's own check with it.
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Discard changes?'), findsOneWidget);
    await tester.tap(find.text('Discard'));
    await tester.pumpAndSettle();
    expect(find.text('open'), findsOneWidget);

    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.text('Discard changes?'), findsNothing);
    expect(await mayLeave(), isTrue);
  });
}
