import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/student/screens/test_attempt_screen.dart';

/// A submit that reached the server but whose reply was lost: the student's
/// retry gets 409. The app said "Time Up! … auto-submitted when the timer ran
/// out", 0%, "Keep practising!" with minutes left on a 2/2 attempt.
class _FakeApi extends Fake implements ApiClient {
  _FakeApi(
      {this.reviewFails = false, this.submitStatus = 409, this.startGone = false});
  final bool reviewFails;
  final int submitStatus;
  final bool startGone;

  @override
  void Function([String? reason])? onUnauthorized;

  @override
  Future<Map<String, dynamic>> startTestAttempt(int testId) async {
    if (startGone) {
      final req = RequestOptions(path: '/student/tests/$testId/start');
      throw DioException(
        requestOptions: req,
        type: DioExceptionType.badResponse,
        response: Response(
            requestOptions: req,
            statusCode: 404,
            data: {'detail': 'Test not found.'}),
      );
    }
    return _attempt;
  }

  static final Map<String, dynamic> _attempt = {
        'title': 'QA test',
        'total_marks': 2,
        'remaining_seconds': 600,
        'is_finalized': false,
        'saved_answers': <String, dynamic>{},
        'questions': [
          for (final i in [1, 2])
            {
              'id': i,
              'type': 'mcq',
              'marks': 1,
              'question': 'Question $i',
              'options': {'A': 'Right $i', 'B': 'Wrong $i'},
            },
        ],
      };

  @override
  Future<Map<String, dynamic>> saveTestAnswers(
          int testId, Map<String, dynamic> answers) async =>
      {'remaining_seconds': 600};

  @override
  Future<Map<String, dynamic>> submitTest(
      int testId, Map<String, dynamic> answers, bool autoSubmitted) async {
    final req = RequestOptions(path: '/student/tests/$testId/submit');
    throw DioException(
      requestOptions: req,
      type: DioExceptionType.badResponse,
      response: Response(
          requestOptions: req,
          statusCode: submitStatus,
          data: {
            'detail': submitStatus == 404
                ? 'Test not found.'
                : 'You have already submitted this test.'
          }),
    );
  }

  @override
  Future<Map<String, dynamic>> getTestReview(int testId) async {
    if (reviewFails) throw Exception('offline');
    return {'score': 2, 'total_marks': 2, 'auto_submitted': false};
  }

  @override
  Future<List<dynamic>> getPendingTests() async => const [];
  @override
  Future<List<dynamic>> getStudentCompletedTests() async => const [];
}

Future<void> _submitAfterLostReply(WidgetTester tester, _FakeApi api) async {
  final router = GoRouter(
    initialLocation: '/tests',
    routes: [
      GoRoute(
        path: '/tests',
        builder: (_, __) => const Scaffold(body: Text('Tests list')),
        routes: [
          GoRoute(
              path: 'attempt',
              builder: (_, __) => const TestAttemptScreen(testId: 7)),
        ],
      ),
    ],
  );
  await tester.pumpWidget(ProviderScope(
    overrides: [apiClientProvider.overrideWithValue(api)],
    child: MaterialApp.router(theme: AppTheme.lightTheme, routerConfig: router),
  ));
  router.push('/tests/attempt');
  await tester.pumpAndSettle();
  await tester.tap(find.text('I understand'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Right 1'));
  await tester.pump();
  await tester.binding.handlePopRoute();
  await tester.pumpAndSettle();
  await tester.tap(find.text('Submit'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a 409 shows the score the server kept', (tester) async {
    await _submitAfterLostReply(tester, _FakeApi());
    expect(find.text('Test Submitted!'), findsOneWidget);
    expect(find.text('100%'), findsOneWidget);
    expect(find.text('Time Up!'), findsNothing);
    await tester.tap(find.text('Done'));
    await tester.pumpAndSettle();
    expect(find.text('Tests list'), findsOneWidget);
  });

  testWidgets('if the score cannot be loaded, no invented 0%', (tester) async {
    await _submitAfterLostReply(tester, _FakeApi(reviewFails: true));
    expect(find.text('0%'), findsNothing);
    expect(find.textContaining('already submitted'), findsOneWidget);
    expect(find.text('Tests list'), findsOneWidget);
  });

  // The teacher deleted the test mid-attempt. Submit failed with "Test not
  // found." and stayed; Back only retried it, so there was no way out.
  testWidgets('a test removed mid-attempt lets the student out', (tester) async {
    await _submitAfterLostReply(tester, _FakeApi(submitStatus: 404));
    expect(find.text('Test removed'), findsOneWidget);
    expect(find.textContaining('Submission failed'), findsNothing);
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(find.text('Tests list'), findsOneWidget);
  });

  // Deleted after the list loaded: Start opened "Test not found" with no app
  // bar or button.
  testWidgets('a test gone before it starts has a way back', (tester) async {
    final router = GoRouter(
      initialLocation: '/tests',
      routes: [
        GoRoute(
          path: '/tests',
          builder: (_, __) => const Scaffold(body: Text('Tests list')),
          routes: [
            GoRoute(
                path: 'attempt',
                builder: (_, __) => const TestAttemptScreen(testId: 7)),
          ],
        ),
      ],
    );
    await tester.pumpWidget(ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(_FakeApi(startGone: true))
      ],
      child:
          MaterialApp.router(theme: AppTheme.lightTheme, routerConfig: router),
    ));
    router.push('/tests/attempt');
    await tester.pumpAndSettle();
    expect(find.text('Test not found or has no questions.'), findsOneWidget);
    await tester.tap(find.text('Back to tests'));
    await tester.pumpAndSettle();
    expect(find.text('Tests list'), findsOneWidget);
  });
}
