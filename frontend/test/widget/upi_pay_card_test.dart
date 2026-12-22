// The Pay button (2026-12-22): the phone's UPI app opens with the school's
// UPI ID, the amount and the student's name filled in.
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/fees.dart';
import 'package:mindforge/core/utils/upi_link.dart';
import 'package:mindforge/core/widgets/qr_view.dart';
import 'package:mindforge/core/widgets/upi_pay_card.dart';

PaymentInfoModel _info({String? upi = 'school.fees@okhdfcbank'}) =>
    PaymentInfoModel(
        id: 1, slot: 1, accountHolder: 'Greenwood & Sons Trust',
        upiId: upi, updatedAt: DateTime(2026));

StudentFeeSummaryModel _fees(
        {double due = 25000, String name = 'asha_rao', int id = 7, bool set = true}) =>
    StudentFeeSummaryModel(
        studentId: id, studentName: name, academicYear: '2026-27', grade: 9,
        totalFee: 75000, totalPaid: 75000 - due, balanceDue: due, feeSet: set,
        payments: const []);

Future<void> _pump(WidgetTester t, StudentFeeSummaryModel fees,
        Future<bool> Function(Uri) launcher) =>
    t.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: UpiPayCard(
                    fees: fees, info: _info(), launcher: launcher)))));

void main() {
  test('the link carries the payee, amount and note, safely encoded', () {
    final link = upiPayLink(
        upiId: 'school.fees@okhdfcbank', payeeName: 'Greenwood & Sons',
        amount: 25000.5, note: 'Fees asha rao Grade 9 2026-27');
    expect(link, startsWith('upi://pay?pa=school.fees@okhdfcbank&'));
    expect(link, isNot(contains('+')));
    expect(Uri.parse(link).queryParameters, {
      'pa': 'school.fees@okhdfcbank', 'pn': 'Greenwood & Sons',
      'am': '25000.50', 'cu': 'INR', 'tn': 'Fees asha rao Grade 9 2026-27',
    });
  });

  test('the note is plain, and a long name never pushes out the grade', () {
    expect(feeNote(studentName: 'asha_rao&am=1', grade: 9, year: '2026-27'),
        'Fees asha rao am 1 Grade 9 2026-27');
    final long = feeNote(studentName: 'a' * 80, grade: 10, year: '2026-27');
    expect(long.length, lessThanOrEqualTo(50));
    expect(long, endsWith('Grade 10 2026-27'));
    expect(feeNote(grade: 9, year: '2026-27'), 'Fees Grade 9 2026-27');
  });

  test('shown only when something is owed and there is a UPI ID', () {
    expect(UpiPayCard.canShow(_fees(), _info()), isTrue);
    expect(UpiPayCard.canShow(_fees(due: 0), _info()), isFalse);
    expect(UpiPayCard.canShow(_fees(set: false), _info()), isFalse);
    expect(UpiPayCard.canShow(_fees(), _info(upi: null)), isFalse);
  });

  testWidgets('starts at the balance; a part payment opens with that amount',
      (t) async {
    final opened = <Uri>[];
    await _pump(t, _fees(), (u) async { opened.add(u); return true; });
    await t.tap(find.text('Pay ₹25,000 with UPI'));
    await t.pump();
    expect(opened.single.queryParameters['am'], '25000.00');
    expect(opened.single.queryParameters['tn'], 'Fees asha rao Grade 9 2026-27');

    await t.enterText(find.byType(TextField), '10000');
    await t.pump();
    await t.tap(find.text('Pay ₹10,000 with UPI'));
    expect(opened.last.queryParameters['am'], '10000.00');
  });

  testWidgets('more than the balance, zero or nothing cannot be paid', (t) async {
    final opened = <Uri>[];
    await _pump(t, _fees(), (u) async { opened.add(u); return true; });
    for (final (typed, says) in [
      ('25001', 'Only ₹25,000 is due'), ('0', 'Enter ₹1 or more'), ('', 'Enter ₹1 or more'),
    ]) {
      await t.enterText(find.byType(TextField), typed);
      await t.pump();
      expect(find.text(says), findsOneWidget);
      await t.tap(find.text('Pay with UPI'));
    }
    expect(opened, isEmpty);
  });

  testWidgets('no UPI app: says so and shows the QR code', (t) async {
    await _pump(t, _fees(), (_) async => throw Exception('no app'));
    expect(find.byType(QrView), findsNothing);
    await t.tap(find.text('Pay ₹25,000 with UPI'));
    await t.pump();
    expect(find.textContaining('No UPI app opened'), findsOneWidget);
    expect(t.widget<QrView>(find.byType(QrView)).data, contains('am=25000.00'));
  });

  testWidgets('switching child starts again from that child\'s balance and name',
      (t) async {
    Future<bool> ok(Uri _) async => true;
    await _pump(t, _fees(), ok);
    await t.enterText(find.byType(TextField), '500');
    await _pump(t, _fees(id: 8, name: 'vir', due: 9000), ok);
    expect(find.text('Pay ₹9,000 with UPI'), findsOneWidget);
    expect(find.textContaining('Fees vir Grade 9'), findsOneWidget);
  });

  testWidgets('a computer shows the QR code and no Pay button', (t) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.macOS;
    await _pump(t, _fees(), (_) async => true);
    expect(find.byType(QrView), findsOneWidget);
    expect(find.textContaining('with UPI'), findsNothing);
    debugDefaultTargetPlatformOverride = null;
  });
}
