// The admin's Add Fee Structure fields started as the text "0", so typing
// 25000 read "025000" (iPhone SE, 2026-12-11). They now start empty with a
// grey "0" hint, and an existing ₹0 fee opens empty for editing.
//
// The form also started on a grade that already had a structure, so the
// admin confirmed it and then got "already exists". It now offers only the
// grades still without one.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/fees.dart';
import 'package:mindforge/features/admin/screens/fees_screen.dart';

void main() {
  test('a zero fee edits as an empty field', () {
    expect(feeFieldText(0), '');
    expect(feeFieldText(0.0), '');
  });

  test('other fees keep their amount', () {
    expect(feeFieldText(25000), '25000');
    expect(feeFieldText(1500.5), '1500.50');
  });

  test('no fee field starts with the text "0"', () {
    final src =
        File('lib/features/admin/screens/fees_screen.dart').readAsStringSync();
    expect(src.contains("TextEditingController(text: '0')"), isFalse);
    expect(src.contains("hintText: '0'"), isTrue);
  });

  FeeStructureModel fee(int grade) => FeeStructureModel(
      id: grade,
      academicYear: '2026-27',
      grade: grade,
      baseAmount: 25000,
      economicsFee: 0,
      computerFee: 0,
      aiFee: 0,
      totalAmount: 25000);

  test('Add Fee Structure offers only grades without one', () {
    expect(gradesWithoutFee(const [9, 10], const []), [9, 10]);
    expect(gradesWithoutFee(const [9, 10], [fee(9)]), [10]);
    expect(gradesWithoutFee(const [9, 10], [fee(9), fee(10)]), isEmpty);
    expect(gradesWithoutFee(const [8, 9, 10], [fee(9)]), [8, 10]);
  });
}
