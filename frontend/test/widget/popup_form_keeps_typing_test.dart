// A tap outside a pop-up form threw away what was typed, without asking
// (Teacher Profiles editor, QA 2026-12-19).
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
import 'package:mindforge/features/admin/screens/teachers_screen.dart';
import 'package:mindforge/features/admin/screens/users_screen.dart';
import '../helpers/hold.dart';

class _Api implements ApiClient {
  final edits = <(int, Map<String, dynamic>)>[];
  @override
  Future<Map<String, dynamic>> editUser(
      int userId, Map<String, dynamic> data) async {
    edits.add((userId, data));
    return {};
  }

  bool revokeFails = false;
  var feeLoads = 0;

  @override
  Future<void> revokeUser(int userId) async {
    if (revokeFails) throw Exception('offline');
  }

  @override
  Future<List<dynamic>> getFeeSummaries(String academicYear) async {
    feeLoads++;
    return [
      {'student_id': 1, 'total_paid': 100000.0, 'balance_due': 25000.0},
    ];
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Future<void> _pump(WidgetTester tester, Widget screen,
    {Size size = const Size(375, 667), _Api? api}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  final asha = UserModel.fromJson(const {
    'id': 1,
    'username': 'asha_krishnamurthy_venkataraman_2026',
    'role': 'student',
    'is_active': true,
    'is_approved': true,
    'created_at': '2026-12-19T10:00:00Z',
    'grade': 9,
    'parent_user_id': 2,
    'parent_username': 'meera',
  });
  await tester.pumpWidget(ProviderScope(
    overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      apiClientProvider.overrideWithValue(api ?? _Api()),
      schoolGradesProvider.overrideWithValue(const [8, 9, 10]),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      currentAcademicYearProvider
          .overrideWith((ref) async => {'id': 1, 'year_label': '2026-27'}),
      pendingUsersProvider.overrideWith((ref) async => []),
      allUsersProvider.overrideWith((ref, p) async => [asha]),
      adminTeachersProvider.overrideWith((ref) async => [
            {'id': 7, 'username': 'mr_rao', 'bio': 'Old bio', 'subjects': <String>[]},
          ]),
    ],
    child: MaterialApp.router(
      routerConfig:
          GoRouter(routes: [GoRoute(path: '/', builder: (_, __) => screen)]),
    ),
  ));
  await tester.pump(const Duration(milliseconds: 500));
  await tester.pump(const Duration(milliseconds: 500));
}

Future<void> _openUser(WidgetTester tester) async {
  await tester.tap(find.text('Active Users'));
  await tester.pumpAndSettle();
  await tester.tap(find.byIcon(Icons.edit_outlined).first);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('teacher editor asks before losing a typed description',
      (tester) async {
    await _pump(tester, const AdminTeachersScreen());
    await tester.tap(find.text('Edit'));
    await tester.pumpAndSettle();

    // Nothing typed: a tap outside just closes it.
    await tester.tapAt(const Offset(5, 5));
    await tester.pumpAndSettle();
    expect(find.text('Edit mr_rao'), findsNothing);

    await tester.tap(find.text('Edit'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), 'Teaches with stories');
    await tester.tapAt(const Offset(5, 5));
    await tester.pumpAndSettle();
    expect(find.text('Discard changes?'), findsOneWidget);
    await tester.tap(find.text('Keep editing'));
    await tester.pumpAndSettle();
    expect(find.text('Teaches with stories'), findsOneWidget);

    await tester.tapAt(const Offset(5, 5));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Discard'));
    await tester.pumpAndSettle();
    expect(find.text('Edit mr_rao'), findsNothing);
  });

  testWidgets('teacher editor fits a small phone with the keyboard up',
      (tester) async {
    await _pump(tester, const AdminTeachersScreen());
    await tester.tap(find.text('Edit'));
    await tester.pumpAndSettle();
    tester.view.viewInsets = const FakeViewPadding(bottom: 260);
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });

  testWidgets('edit user asks before losing changes, and fits a long name',
      (tester) async {
    await _pump(tester, const AdminUsersScreen());
    await _openUser(tester);
    expect(tester.takeException(), isNull);
    await tester.enterText(
        find.widgetWithText(TextField, 'asha_krishnamurthy_venkataraman_2026'),
        'asha');
    // The form fills a small phone, so there is no outside to tap.
    await tester.tap(find.byTooltip('Close'));
    await tester.pumpAndSettle();
    expect(find.text('Discard changes?'), findsOneWidget);
    await tester.tap(find.text('Discard'));
    await tester.pumpAndSettle();
    expect(find.text('Save Changes'), findsNothing);
  });

  testWidgets("renaming only the parent isn't reported as no change",
      (tester) async {
    final api = _Api();
    await _pump(tester, const AdminUsersScreen(),
        size: const Size(800, 1400), api: api);
    await _openUser(tester);
    await tester.enterText(find.widgetWithText(TextField, 'meera'), 'meera_k');
    await tester.tap(find.text('Save Changes'));
    await tester.pumpAndSettle();
    expect(api.edits.single.$1, 2);
    expect(find.textContaining('Parent username → "meera_k"'), findsOneWidget);
    expect(find.text('No changes made.'), findsNothing);
  });

  testWidgets('removing a student warns about their fees, and a failure shows',
      (tester) async {
    final api = _Api()..revokeFails = true;
    await _pump(tester, const AdminUsersScreen(),
        size: const Size(800, 1000), api: api);
    await tester.tap(find.text('Active Users'));
    await tester.pumpAndSettle();
    await tester.tap(find.byIcon(Icons.block).first);
    await tester.pumpAndSettle();
    expect(find.textContaining('has paid ₹1,00,000 and owes ₹25,000'),
        findsOneWidget);
    await holdToConfirm(tester, 'Revoke');
    await tester.pumpAndSettle();
    expect(find.textContaining("Couldn't remove"), findsOneWidget);
  });
}
