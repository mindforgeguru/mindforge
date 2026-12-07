import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/fees.dart';

// The server sends `refund_due` when a student paid beyond their fee, e.g.
// after an optional subject was removed (7 Dec 2026: ₹25,000 paid of ₹20,000
// showed as "Balance ₹0", the ₹5,000 surplus shown nowhere).
Map<String, dynamic> _json(Map<String, dynamic> extra) => {
      'student_id': 1,
      'academic_year': '2028-29',
      'grade': 8,
      'total_fee': 20000,
      'total_paid': 25000,
      'balance_due': 0,
      'payments': <dynamic>[],
      ...extra,
    };

void main() {
  test('reads the refund the server works out', () {
    expect(StudentFeeSummaryModel.fromJson(_json({'refund_due': 5000})).refundDue, 5000);
  });

  test('an older server without the field means no refund', () {
    expect(StudentFeeSummaryModel.fromJson(_json({})).refundDue, 0);
  });
}
