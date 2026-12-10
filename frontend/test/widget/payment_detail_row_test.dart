// The Pay tab's details wrap and copy on tap (2026-12-10): on an iPhone SE a
// UPI ID was cut to "greenwoodacademy.fees@okhdfc..." and nothing could be
// copied into a banking app.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/payment_detail_row.dart';

void main() {
  const upi = 'greenwoodacademy.fees@okhdfcbank';

  Widget host() => const MaterialApp(
        home: Scaffold(
          body: SizedBox(
            width: 300, // an iPhone SE card is about this wide
            child: PaymentDetailRow(
                icon: Icons.qr_code, label: 'UPI ID', value: upi),
          ),
        ),
      );

  testWidgets('a long value is shown whole', (tester) async {
    await tester.pumpWidget(host());
    final text = tester.widget<RichText>(find.byWidgetPredicate((w) =>
        w is RichText && w.text.toPlainText().startsWith('UPI ID')));
    expect(text.text.toPlainText(), 'UPI ID: $upi');
    expect(text.overflow, isNot(TextOverflow.ellipsis));
    expect(tester.takeException(), isNull);
  });

  testWidgets('tapping copies the value', (tester) async {
    String? copied;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
        SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData') {
        copied = (call.arguments as Map)['text'] as String;
      }
      return null;
    });
    await tester.pumpWidget(host());
    await tester.tap(find.byType(PaymentDetailRow));
    await tester.pump();
    expect(copied, upi);
    expect(find.text('UPI ID copied'), findsOneWidget);
  });
}
