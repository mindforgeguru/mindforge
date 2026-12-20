import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/fee_totals.dart';

Map<String, dynamic> _s(num fee, num paid, num due, [num refund = 0]) => {
      'total_fee': fee, 'total_paid': paid, 'balance_due': due, 'refund_due': refund,
    };

void main() {
  test('Reports calls a fee what the Payments page does', () {
    expect(feeStatusLabel(_s(0, 0, 0)), 'No fee set');
    expect(feeStatusLabel(_s(0, 112500, 0)), 'No fee set');
    expect(feeStatusLabel(_s(100000, 110000, 0, 10000)), 'Refund due: ₹10,000');
    expect(feeStatusLabel(_s(125000, 100000, 25000)), 'Due: ₹25,000');
    expect(feeStatusLabel(_s(125000, 125000, 0)), 'Paid');
  });
}
