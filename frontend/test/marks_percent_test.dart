import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/marks.dart';

void main() {
  // Same rule as the admin's marks report: totals over totals.
  test('a bigger test counts more', () {
    final p = marksPercent([(obtained: 9.0, max: 10.0), (obtained: 20.0, max: 50.0)]);
    expect(p, closeTo(48.33, 0.01)); // not (90 + 40) / 2 = 65
  });

  test('a missed test is a 0-mark row and counts', () {
    expect(marksPercent([(obtained: 10.0, max: 10.0), (obtained: 0.0, max: 10.0)]), 50);
  });

  test('nothing to count', () {
    expect(marksPercent([]), 0);
  });
}
