import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/admin/providers/admin_provider.dart';
import 'package:mindforge/features/admin/screens/fees_screen.dart';

class _Api extends Fake implements ApiClient {
  final payments = <Map<String, dynamic>>[
    {'id': 1, 'amount': 25000.0, 'notes': 'Cheque', 'paid_at': '2026-12-01T09:00:00Z'},
  ];

  @override
  void Function([String? reason])? onUnauthorized;

  @override
  Future<Map<String, dynamic>> recordFeePayment(Map<String, dynamic> data,
      {String? idempotencyKey}) async {
    final row = {...data, 'id': payments.length + 1};
    payments.insert(0, row); // newest first, as the server lists them
    return row;
  }

  Map<String, dynamic> summary(int id, String name) {
    final mine = id == 7 ? payments : <Map<String, dynamic>>[];
    final paid = mine.fold<double>(0, (t, p) => t + (p['amount'] as double));
    return {
      'student_id': id,
      'username': name,
      'grade': id == 7 ? 9 : 8,
      'total_fee': 125000.0,
      'total_paid': paid,
      'balance_due': 125000.0 - paid,
      'refund_due': 0,
      'payments': [...mine],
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
      paymentInfoProvider.overrideWith((ref) async => []),
      feeSummariesProvider.overrideWith((ref, y) async =>
          [api.summary(6, 'diya'), api.summary(7, 'aarav')]),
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
  await tester.tap(find.text('Payments'));
  await tester.pumpAndSettle();
}

// Rows had no key: a new payment went on top and its row kept the form text of
// the payment it pushed down, so Edit then Save would have overwritten the new
// ₹30,000 with the old ₹25,000 (QA 2026-12-19).
void main() {
  testWidgets('editing a just-recorded payment starts from its own amount',
      (tester) async {
    final api = _Api();
    await _open(tester, api);
    await tester.tap(find.text('aarav').last);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), '30000');
    await tester.enterText(find.byType(TextField).at(1), 'UPI');
    await tester.tap(find.text('Record Payment').last);
    await tester.pumpAndSettle();
    expect(api.payments.length, 2);

    await tester.tap(find.byTooltip('Edit').first);
    await tester.pumpAndSettle();
    expect(find.widgetWithText(TextField, '30000'), findsOneWidget);
    expect(find.widgetWithText(TextField, 'UPI'), findsOneWidget);
    expect(find.widgetWithText(TextField, '25000'), findsNothing);
  });

  testWidgets("an amount typed for one student doesn't move to another",
      (tester) async {
    await _open(tester, _Api());
    await tester.tap(find.text('diya').last); // the first card
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), '5000');
    await tester.pump();
    await tester.tap(find.text('All Grades'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Grade 9').last); // leaves only aarav
    await tester.pumpAndSettle();
    expect(find.text('aarav'), findsWidgets);
    expect(find.widgetWithText(TextField, '5000'), findsNothing);
  });
}
