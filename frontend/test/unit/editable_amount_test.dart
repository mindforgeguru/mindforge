import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/currency.dart';

void main() {
  test('whole rupees edit without decimals', () {
    expect(editableAmount(40000), '40000');
    expect(editableAmount(40000.0), '40000');
  });

  test('paise survive into the edit field', () {
    expect(editableAmount(0.5), '0.50');
    expect(editableAmount(1250.75), '1250.75');
  });
}
