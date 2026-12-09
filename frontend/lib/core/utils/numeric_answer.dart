// Marks a numerical answer by its number, as the server does
// (backend/app/core/numeric_answer.py): every number in the key must appear,
// the answer's first number must be the key's first, units are ignored, and
// numbers agree to the precision of the less precise one. Returns null when
// the key has no number (word matching applies then).
//
// Word matching marked "21 m/s" right for a key of "20 m/s" and "20m/s"
// wrong (2026-12-09).

final _thousands = RegExp(r'(?<=\d),(?=\d{3}(?!\d))');
final _number = RegExp(r'-?\d+(?:\.\d+)?');

List<(double, int)> _numbers(String text) => _number
    .allMatches(text.replaceAll(_thousands, ''))
    .map((m) {
      final s = m.group(0)!;
      final dot = s.indexOf('.');
      return (double.parse(s), dot < 0 ? 0 : s.length - dot - 1);
    })
    .toList();

bool _agree((double, int) a, (double, int) b) {
  final places = a.$2 < b.$2 ? a.$2 : b.$2;
  var tol = 0.5;
  for (var i = 0; i < places; i++) {
    tol /= 10;
  }
  return (a.$1 - b.$1).abs() <= tol + 1e-9;
}

bool? numericAnswerIsCorrect(String student, String key) {
  final want = _numbers(key);
  if (want.isEmpty) return null;
  final got = _numbers(student);
  if (got.isEmpty || !_agree(got.first, want.first)) return false;
  return want.every((w) => got.any((g) => _agree(g, w)));
}
