import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/school_time.dart';

/// Due dates arrive date-only (`2026-12-05`), so they parse as midnight.
DateTime dueIn(int days) {
  final n = schoolNow();
  return DateTime.parse(DateTime(n.year, n.month, n.day + days)
      .toIso8601String()
      .substring(0, 10));
}

void main() {
  test('homework due today counts as due soon', () {
    expect(schoolDaysUntil(dueIn(0)), 0);
    expect(isDueSoon(dueIn(0)), isTrue);
  });

  test('tomorrow and the day after are due soon; later is not', () {
    expect(isDueSoon(dueIn(1)), isTrue);
    expect(isDueSoon(dueIn(2)), isTrue);
    expect(isDueSoon(dueIn(3)), isFalse);
  });

  test('past or missing due dates are not due soon', () {
    expect(schoolDaysUntil(dueIn(-1)), -1);
    expect(isDueSoon(dueIn(-1)), isFalse);
    expect(isDueSoon(null), isFalse);
  });
}
