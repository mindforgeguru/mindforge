import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/answer_text.dart';

// Same cases as backend/tests/test_answer_text.py (2026-12-09).
void main() {
  test('punctuation, case and spacing do not matter', () {
    for (final c in [
      ['photosynthesis.', 'Photosynthesis'],
      ['carbon  dioxide', 'carbon dioxide'],
      ['carbon dioxide', 'Carbon-dioxide'],
      ['newtons', "Newton's"],
      ['प्रकाश संश्लेषण।', 'प्रकाश संश्लेषण'],
      ['Mitochondria!', 'mitochondria'],
    ]) {
      expect(normalizeAnswer(c[0]), normalizeAnswer(c[1]), reason: '$c');
    }
  });

  test('different words stay different, vowel signs kept', () {
    expect(normalizeAnswer('nucleus') == normalizeAnswer('mitochondria'), isFalse);
    expect(normalizeAnswer('कमल') == normalizeAnswer('कमला'), isFalse);
    expect(normalizeAnswer('किताब'), 'किताब');
    expect(normalizeAnswer('.'), '');
  });

  test('invisible format characters are dropped, not spaced (2026-12-13)', () {
    expect(normalizeAnswer('mito\u200Bchondria'), normalizeAnswer('Mitochondria'));
    expect(normalizeAnswer('\u0915\u094D\u200D\u0937'), normalizeAnswer('\u0915\u094D\u0937'));
  });
}
