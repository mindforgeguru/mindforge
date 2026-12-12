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

  test('Indian grouping, leading point, minus sign (2026-12-13)', () {
    expect(numericAnswerIsCorrect('1,00,000', '100000'), isTrue);
    expect(numericAnswerIsCorrect('10,50,000 rupees', '1050000'), isTrue);
    expect(numericAnswerIsCorrect('1,000,000', '10,00,000'), isTrue);
    expect(numericAnswerIsCorrect('3,45', '345'), isFalse);
    expect(numericAnswerIsCorrect('.5', '0.5'), isTrue);
    expect(numericAnswerIsCorrect('\u22125', '-5'), isTrue);
    expect(numericAnswerIsCorrect('-5', '5'), isFalse);
  });

  test('a unit power is not a number to match (2026-12-13)', () {
    expect(numericAnswerIsCorrect('9.8', '9.8 m/s^2'), isTrue);
    expect(numericAnswerIsCorrect('9.8', '9.8 m/s2'), isTrue);
    expect(numericAnswerIsCorrect('5', '5 cm^2'), isTrue);
    expect(numericAnswerIsCorrect('6.02', '6.02 × 10^23'), isFalse);
    expect(numericAnswerIsCorrect('Rs5', '5'), isTrue);
  });

  test('fractions are read by value (2026-12-13)', () {
    expect(numericAnswerIsCorrect('0.5', '1/2'), isTrue);
    expect(numericAnswerIsCorrect('2/4', '1/2'), isTrue);
    expect(numericAnswerIsCorrect('2 1/2', '5/2'), isTrue);
    expect(numericAnswerIsCorrect('3/4', '1/2'), isFalse);
    expect(numericAnswerIsCorrect('20 m/s', '20 m/s'), isTrue);
  });
}
