// The admin approves sign-ups from these cards, but they showed only the name,
// the role and the date: not the grade, the parent or the phone. And when the
// server refused an approval, nothing was shown (QA 2026-12-19).
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/user.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/admin/providers/admin_provider.dart';
import 'package:mindforge/features/admin/screens/users_screen.dart';

class _Api implements ApiClient {
  _Api(this.refuse);
  final bool refuse;
  final approved = <int>[];

  @override
  Future<Map<String, dynamic>> approveUser(int userId) async {
    approved.add(userId);
    if (refuse) {
      final req = RequestOptions(path: '/x');
      throw DioException(
        requestOptions: req,
        type: DioExceptionType.badResponse,
        response: Response(requestOptions: req, statusCode: 409, data: {
          'detail': '"asha" looks the same as the existing account "Asha".'
        }),
      );
    }
    return {};
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

UserModel _user(int id, String name, String role, Map<String, dynamic> more) =>
    UserModel.fromJson({
      'id': id,
      'username': name,
      'role': role,
      'is_active': true,
      'is_approved': false,
      'created_at': '2026-12-19T10:00:00Z',
      ...more,
    });

final _asha = _user(1, 'asha', 'student', {
  'grade': 9,
  'parent_username': 'meera',
  'phone': '9000000001',
  'additional_subjects': ['economics', 'ai'],
});

Future<void> _pump(WidgetTester tester, _Api api, List<UserModel> users,
    {double width = 375}) async {
  tester.view.physicalSize = Size(width, 900);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  await tester.pumpWidget(ProviderScope(
    overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      apiClientProvider.overrideWithValue(api),
      schoolGradesProvider.overrideWithValue(const [8, 9, 10]),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      pendingUsersProvider.overrideWith((ref) async => users),
      allUsersProvider.overrideWith((ref, p) async => []),
    ],
    child: MaterialApp.router(
      routerConfig: GoRouter(routes: [
        GoRoute(path: '/', builder: (_, __) => const AdminUsersScreen()),
      ]),
    ),
  ));
  await tester.pump(const Duration(milliseconds: 500));
  await tester.pump(const Duration(milliseconds: 500));
}

void main() {
  testWidgets('each request shows what the admin needs to decide',
      (tester) async {
    await _pump(tester, _Api(false), [
      _asha,
      _user(2, 'meera', 'parent', {
        'student_usernames': ['asha', 'ravi'],
      }),
      _user(3, 'mr_rao', 'teacher', {
        'teachable_subjects': ['Physics'],
      }),
    ]);
    expect(find.text('Grade 9 · Economics, AI'), findsOneWidget);
    expect(find.text('Parent: meera'), findsOneWidget);
    expect(find.text('Phone: 9000000001'), findsOneWidget);
    expect(find.text('Students: asha, ravi'), findsOneWidget);
    expect(find.text('Teaches: Physics'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('a refused approval says why', (tester) async {
    await _pump(tester, _Api(true), [_asha]);
    await tester.tap(find.text('Approve'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.textContaining('looks the same as the existing account'),
        findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('a double tap approves once', (tester) async {
    final api = _Api(false);
    await _pump(tester, api, [_asha]);
    await tester.tap(find.text('Approve'));
    await tester.tap(find.text('Approve'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text('asha approved!'), findsOneWidget);
    expect(api.approved.length, 1);
  });

  // QA 2026-12-21: on a phone the buttons beside the details left the name a
  // third of the card, so a long username broke over four lines.
  testWidgets('on a phone the buttons go under the details', (tester) async {
    const long = 'venkatasubramanian_ramakrishnan';
    await _pump(tester, _Api(false), [_user(4, long, 'student', {'grade': 8})]);
    final name = tester.getRect(find.text(long));
    final approve = tester.getRect(find.text('Approve'));
    expect(name.width, greaterThan(220));
    expect(approve.top, greaterThan(name.bottom));
  });

  testWidgets('on a tablet the buttons stay beside the details',
      (tester) async {
    await _pump(tester, _Api(false), [_asha], width: 800);
    final name = tester.getRect(find.text('asha'));
    final approve = tester.getRect(find.text('Approve'));
    expect(approve.left, greaterThan(name.right));
  });
}
