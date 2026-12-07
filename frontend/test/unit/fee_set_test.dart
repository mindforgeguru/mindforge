import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/fees.dart';

Map<String, dynamic> _json([Map<String, dynamic> extra = const {}]) => {
      'student_id': 1,
      'academic_year': '2028-29',
      'grade': 8,
      'total_fee': 0,
      'total_paid': 0,
      'balance_due': 0,
      'payments': <dynamic>[],
      ...extra,
    };

void main() {
  test('a fee the school has not set is not "nothing owed"', () {
    expect(StudentFeeSummaryModel.fromJson(_json({'fee_set': false})).feeSet,
        isFalse);
  });

  test('older servers without the flag are treated as set', () {
    expect(StudentFeeSummaryModel.fromJson(_json()).feeSet, isTrue);
  });
}
