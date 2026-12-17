/// File names for a test paper, the same rule as the server's
/// `core/paper_files.py` (the question-paper skill's Rule 8):
/// "grade-10_refraction-of-light_test.pdf" and
/// "grade-10_refraction-of-light_test_answer_key.pdf".
///
/// The app used to name them "<title>_test.pdf" itself, so the server's name
/// never reached the teacher, and a "/" in a title made a broken file name.
String paperFileBase(int? grade, String title) {
  var chapter = title
      .toLowerCase()
      .trim()
      // Letters of any script stay (a Hindi title was named "paper").
      .replaceAll(RegExp(r'[^\p{L}\p{M}\p{N}]+', unicode: true), '-')
      .replaceAll(RegExp(r'^-+|-+$'), '');
  if (chapter.length > 80) chapter = chapter.substring(0, 80);
  chapter = chapter.replaceAll(RegExp(r'-+$'), '');
  if (chapter.isEmpty) chapter = 'paper';
  if (chapter.endsWith('-test')) {
    chapter = chapter.substring(0, chapter.length - '-test'.length);
    if (chapter.isEmpty) chapter = 'paper';
  }
  final prefix = (grade != null && grade != 0) ? 'grade-${grade}_' : '';
  return '$prefix${chapter}_test';
}

String paperFileName(int? grade, String title, {bool answerKey = false}) =>
    '${paperFileBase(grade, title)}${answerKey ? '_answer_key' : ''}.pdf';
