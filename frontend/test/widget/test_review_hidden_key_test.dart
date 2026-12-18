import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/student/providers/student_provider.dart';
import 'package:mindforge/features/student/screens/test_review_screen.dart';

// While a test is still open for the class the review carries no answer key
// (found 2026-10-17: a student who finished early could read every answer and
// pass them on). Without this, the screen compared each answer with an empty
// key and marked everything "Incorrect".
Map<String, dynamic> _review({required bool open}) => {
      'test_id': 1, 'title': 'Cells', 'subject': 'science', 'total_marks': 2.0,
      'score': 1.0,
      'answers_available_at': open ? '2026-10-18T10:00:00Z' : null,
      'student_answers': {'1': 'A', '2': 'photosynthesis'},
      'questions': [
        {'id': 1, 'type': 'mcq', 'marks': 1, 'question': 'Powerhouse of the cell?',
         'options': {'A': 'Mitochondria', 'B': 'Nucleus'}, if (!open) 'answer': 'A'},
        {'id': 2, 'type': 'fill_blank', 'marks': 1, 'question': 'Plants make food by ____.',
         if (!open) 'answer': 'photosynthesis'},
      ],
    };

Future<void> _pump(WidgetTester tester, Map<String, dynamic> review) async {
  await tester.pumpWidget(ProviderScope(
    overrides: [testReviewProvider.overrideWith((ref, id) async => review)],
    child: const MaterialApp(home: TestReviewScreen(testId: 1)),
  ));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('while the test is open: no right or wrong, and a note saying when',
      (tester) async {
    await _pump(tester, _review(open: true));
    expect(find.text('Incorrect'), findsNothing);
    expect(find.text('Correct'), findsNothing);
    expect(find.text('Correct answer'), findsNothing);
    expect(find.text('Answered'), findsNWidgets(2));
    expect(find.textContaining('Correct answers appear when the test closes'), findsOneWidget);
    expect(find.text('photosynthesis'), findsOneWidget);
  });

  testWidgets('once closed: marked as before', (tester) async {
    await _pump(tester, _review(open: false));
    expect(find.text('Correct'), findsNWidgets(2));
    expect(find.textContaining('Correct answers appear'), findsNothing);
  });

  testWidgets('opened again after the test closes: the answers are there',
      (tester) async {
    var open = true;
    await tester.pumpWidget(ProviderScope(
      overrides: [
        testReviewProvider.overrideWith((ref, id) async => _review(open: open)),
      ],
      child: MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(
                builder: (_) => const TestReviewScreen(testId: 1))),
            child: const Text('Open review'),
          ),
        ),
      ),
    ));
    await tester.tap(find.text('Open review'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Correct answers appear'), findsOneWidget);

    await tester.pageBack();
    await tester.pumpAndSettle();
    open = false;
    await tester.tap(find.text('Open review'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Correct answers appear'), findsNothing);
    expect(find.text('Correct'), findsNWidgets(2));
  });

  // True/false had its own badge that ignored the hidden key: every pick got
  // the red "wrong" cross before the test closed, right or not (2026-12-09).
  testWidgets('a true/false pick is not marked wrong while the test is open',
      (tester) async {
    await _pump(tester, {
      'test_id': 1, 'title': 'Water', 'subject': 'science', 'total_marks': 1.0,
      'score': 1.0, 'answers_available_at': '2026-10-18T10:00:00Z',
      'student_answers': {'1': 'True'},
      'questions': [
        {'id': 1, 'type': 'true_false', 'marks': 1,
         'question': 'Water boils at 100 C at sea level.'},
      ],
    });
    final redMarks = find.byWidgetPredicate(
        (w) => w is Icon && w.color == AppColors.error);
    expect(redMarks, findsNothing);
    expect(find.text('Answered'), findsOneWidget);
  });
}
