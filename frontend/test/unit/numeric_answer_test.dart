import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/numeric_answer.dart';

// Same cases as backend/tests/test_numeric_answer.py, so the review's ticks
// agree with the score (2026-12-09).
void main() {
  test('the right number scores, units or not', () {
    for (final c in [
      ['20 m/s', '20 m/s'], ['20m/s', '20 m/s'], ['20', '20 m/s'],
      ['9.81', '9.8 m/s²'], ['0.33 a', '0.333 a'], ['1200 j', '1,200 j'],
      ['-4 c', '-4 °c'], ['20.0 m/s', '20 m/s'],
    ]) {
      expect(numericAnswerIsCorrect(c[0], c[1]), isTrue, reason: '$c');
    }
  });

  test('a wrong number does not', () {
    for (final c in [
      ['21 m/s', '20 m/s'], ['m/s', '20 m/s'], ['50 n', '5 n'], ['', '5 n'],
      ['6 5 n', '5 n'], ['99.4 cm', '100 cm'], ['4 c', '-4 °c'],
    ]) {
      expect(numericAnswerIsCorrect(c[0], c[1]), isFalse, reason: '$c');
    }
  });

  test('a key without a number falls back to words', () {
    expect(numericAnswerIsCorrect('anything', 'zero'), isNull);
  });
}
