import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/fees.dart';
import 'package:mindforge/core/utils/unsaved_guard.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/admin/providers/admin_provider.dart';
import 'package:mindforge/features/admin/screens/fees_screen.dart';

class _Api extends Fake implements ApiClient {
  @override
  void Function([String? reason])? onUnauthorized;

  final rows = <int, Map<String, dynamic>>{};
  int saves = 0;

  // As the server tidies them.
  @override
  Future<Map<String, dynamic>> updatePaymentInfo(
      int slot, Map<String, dynamic> data) async {
    saves++;
    String? clean(String k) =>
        (data[k] as String).isEmpty ? null : data[k] as String;
    return rows[slot] = {
      'id': slot,
      'slot': slot,
      for (final k in data.keys) k: clean(k),
      'account_number': clean('account_number')?.replaceAll(' ', ''),
      'updated_at': '2026-12-19T10:00:0${saves}Z',
    };
  }
}

Future<void> _open(WidgetTester tester, _Api api) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(560, 2000);
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      apiClientProvider.overrideWithValue(api),
      sharedPreferencesProvider.overrideWithValue(prefs),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      schoolGradesProvider.overrideWithValue(const [8, 9]),
      academicYearsProvider.overrideWith((ref) async => []),
      currentAcademicYearProvider
          .overrideWith((ref) async => {'year_label': '2026-27'}),
      feeStructuresProvider.overrideWith((ref, y) async => []),
      paymentInfoProvider.overrideWith((ref) async =>
          api.rows.values.map(PaymentInfoModel.fromJson).toList()),
      feeSummariesProvider.overrideWith((ref, y) async => []),
    ],
    child: MaterialApp.router(
      theme: AppTheme.lightTheme,
      routerConfig: GoRouter(initialLocation: '/admin/fees', routes: [
        GoRoute(
            path: '/admin/fees', builder: (_, __) => const AdminFeesScreen()),
      ]),
    ),
  ));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Payment Info'));
  await tester.pumpAndSettle();
}

Finder _field(String label) => find.widgetWithText(TextField, label);

Future<void> _save(WidgetTester tester) async {
  await tester.tap(find.text('Save Option 1'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Save'));
  await tester.pumpAndSettle();
}

void main() {
  // QA 2026-12-19: looking at the Payments tab wiped a half-typed account.
  testWidgets('typed bank details survive another tab, and leaving asks',
      (tester) async {
    final api = _Api();
    await _open(tester, api);
    await tester.tap(find.text('Option 1'));
    await tester.pumpAndSettle();
    expect(await mayLeave(), isTrue);
    await tester.enterText(_field('Account Number'), '0000 1111 2222');
    await tester.pumpAndSettle();

    await tester.tap(find.text('Payments'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Payment Info'));
    await tester.pumpAndSettle();
    expect(find.text('0000 1111 2222'), findsOneWidget);

    final leave = mayLeave();
    await tester.pumpAndSettle();
    expect(find.text('Discard changes?'), findsOneWidget);
    await tester.tap(find.text('Keep editing'));
    await tester.pumpAndSettle();
    expect(await leave, isFalse);

    // Saved: the form shows what the server kept, and leaving is free.
    await _save(tester);
    expect(api.saves, 1);
    expect(find.text('000011112222'), findsOneWidget);
    expect(await mayLeave(), isTrue);
    expect(find.text('Set'), findsOneWidget);
  });

  testWidgets("an option families can't pay to isn't marked Set",
      (tester) async {
    await _open(tester, _Api());
    await tester.tap(find.text('Option 1'));
    await tester.pumpAndSettle();
    await tester.enterText(_field('Bank Name'), 'QA Bank');
    await _save(tester);
    expect(find.text('Set'), findsNothing);
    expect(find.text('Incomplete'), findsOneWidget);
  });
}
