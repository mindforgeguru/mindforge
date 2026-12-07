import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/fee_totals.dart';

void main() {
  // One overpaid student (or a payment before the grade had a fee) used to
  // cancel out everyone else's dues in the Balance chip.
  test('an overpayment does not hide what others owe', () {
    final t = feeTotals([
      {'total_fee': 40000, 'total_paid': 100000, 'balance_due': 0},
      {'total_fee': 40000, 'total_paid': 0, 'balance_due': 40000},
      {'total_fee': 0, 'total_paid': 3000, 'balance_due': 0},
    ]);
    expect(t.due, 40000);
    expect(t.paid, 103000);
    expect(t.fee, 80000);
  });
}
