import 'currency.dart';

/// The admin's warning before removing a student with fees this year, or null
/// when there is nothing to lose. Removed students leave the Payments page, so
/// what they had paid vanished from "Collected" with no word (QA 2026-12-19).
String? removedStudentFeesWarning(String username, {num paid = 0, num due = 0}) {
  if (paid <= 0 && due <= 0) return null;
  final parts = [
    if (paid > 0) 'has paid ${formatInr(paid)}',
    if (due > 0) 'owes ${formatInr(due)}',
  ];
  return '$username ${parts.join(' and ')}. Once removed, they drop off the '
      'Payments page and its totals, so download what you need from Reports '
      'first.';
}
