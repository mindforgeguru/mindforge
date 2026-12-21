// A teacher saw only each student's score on an online test, so a right
// answer marked wrong ("The Ganges" for Ganga) went unnoticed (QA
// 2026-12-21). Tapping a student now opens their answers, read-only.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/test.dart';
import 'package:mindforge/features/student/screens/test_review_screen.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/test_detail_screen.dart';

final _answers = <String, dynamic>{
  'test_id': 806, 'title': 'GK check', 'subject': 'Social Science',
  'total_marks': 2.0, 'score': 1.0, 'student_name': 'kabir_singh',
  'auto_submitted': false, 'missed': false, 'answers_available_at': null,
  'student_answers': {'1': 'B', '2': 'The Ganges'},
  'correct': {'1': true, '2': false},
  'questions': [
    {'id': 1, 'type': 'mcq', 'marks': 1, 'question': 'Gas for photosynthesis?',
     'options': {'A': 'Oxygen', 'B': 'Carbon dioxide'}, 'answer': 'B'},
    {'id': 2, 'type': 'vsa', 'marks': 1, 'question': 'Longest river in India?',
     'answer': 'Ganga'},
  ],
};

TestModel _test() => TestModel.fromJson({
      'id': 806, 'teacher_id': 1, 'title': 'GK check', 'grade': 9,
      'subject': 'Social Science', 'test_type': 'online',
      'questions': _answers['questions'], 'total_marks': 2,
      'time_limit_minutes': 20, 'is_published': true, 'can_manage': true,
      'created_at': '2026-12-21T10:00:00Z',
    });

void main() {
  testWidgets("the teacher's view names the student and shows the key",
      (tester) async {
    await tester.pumpWidget(ProviderScope(
      overrides: [
        submissionAnswersProvider.overrideWith((ref, ids) async => _answers),
      ],
      child: const MaterialApp(
          home: TestReviewScreen(testId: 806, submissionId: 852)),
    ));
    await tester.pumpAndSettle();
    expect(find.text('kabir_singh'), findsOneWidget);
    expect(find.text("Student's answer"), findsOneWidget);
    expect(find.text('Your answer'), findsNothing);
    expect(find.text('The Ganges'), findsOneWidget);
    expect(find.text('Ganga'), findsOneWidget);
    expect(find.text('Incorrect'), findsOneWidget);
    expect(find.textContaining('Correct answers appear'), findsNothing);
  });

  testWidgets("tapping a student on the test's Grades tab opens their answers",
      (tester) async {
    tester.view.physicalSize = const Size(1000, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    (int, int)? opened;
    await tester.pumpWidget(ProviderScope(
      overrides: [
        testSubmissionsProvider.overrideWith((ref, id) async => [
              {'id': 852, 'student_id': 31, 'student_name': 'kabir_singh',
               'score': 1.0, 'submitted_at': '2026-12-21T10:10:00Z',
               'auto_submitted': false, 'missed': false},
            ]),
        submissionAnswersProvider.overrideWith((ref, ids) async {
          opened = ids;
          return _answers;
        }),
      ],
      child: MaterialApp(home: TestDetailScreen(test: _test())),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Grades'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('kabir_singh'));
    await tester.pumpAndSettle();
    expect(opened, (806, 852));
    expect(find.text("Student's answer"), findsOneWidget);
  });
}
