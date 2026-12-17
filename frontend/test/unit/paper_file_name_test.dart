import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/paper_file_name.dart';

// Same cases as the server's tests/test_paper_skill.py::test_file_names.
void main() {
  test('named like the server: grade, chapter, kind', () {
    expect(paperFileName(10, 'Refraction of Light'), 'grade-10_refraction-of-light_test.pdf');
    expect(paperFileName(9, 'Chapter 3 Test'), 'grade-9_chapter-3_test.pdf');
    expect(paperFileName(8, '!!!'), 'grade-8_paper_test.pdf');
    expect(paperFileName(9, 'Light Reflection Unit Test', answerKey: true),
        'grade-9_light-reflection-unit_test_answer_key.pdf');
  });
  test('a slash in the title cannot make a folder', () {
    expect(paperFileName(9, 'Light / Optics'), 'grade-9_light-optics_test.pdf');
  });

  test('a Hindi or Gujarati title keeps its words, as the server names it', () {
    expect(paperFileName(8, 'घन और घनमूल'), 'grade-8_घन-और-घनमूल_test.pdf');
    expect(paperFileName(8, 'ઘન અને ઘનમૂળ'), 'grade-8_ઘન-અને-ઘનમૂળ_test.pdf');
    expect(paperFileName(8, 'Café Test'), 'grade-8_café_test.pdf');
    expect(paperFileName(8, 'Light 🌈'), 'grade-8_light_test.pdf');
  });
}
