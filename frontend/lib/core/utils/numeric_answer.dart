// Marks a numerical answer by its number, as the server does
// (backend/app/core/numeric_answer.py): every number in the key must appear,
// the answer's first number must be the key's first, units are ignored, and
// numbers agree to the precision of the less precise one. Returns null when
// the key has no number (word matching applies then).
//
// Word matching marked "21 m/s" right for a key of "20 m/s" and "20m/s"
// wrong (2026-12-09).

// Grouping as on the server: 1,200 / 1,000,000 / Indian 1,00,000 (2026-12-13).
final _grouped = RegExp(r'(?<![\d,])\d{1,3}(?:,\d{2})*(?:,\d{3})+(?!\d|,\d)');
final _number = RegExp(r'-?(?:\d+(?:\.\d+)?|(?<![\w.])\.\d+)');
// A unit's power isn't a number to match ("9.8 m/s^2", "cm2"); "10^23" is.
final _caretPower = RegExp(r'(?<=[^\W\d_])\s*\^\s*-?\d+', unicode: true);
final _barePower = RegExp(r'(?<![^\W\d_])(km|cm|mm|kg|m|s|g)-?[1-3](?![\d.])', unicode: true);
final _minus = RegExp('[\u2212\u2013\u2012\uFE63\uFF0D]');

List<(double, int)> _numbers(String text) => _number
    .allMatches(text
        .replaceAll(_minus, '-')
        .replaceAll(_caretPower, '')
        .replaceAllMapped(_barePower, (m) => m.group(1)!)
        .replaceAllMapped(_grouped, (m) => m.group(0)!.replaceAll(',', '')))
    .map((m) {
      var s = m.group(0)!;
      if (s.startsWith('.') || s.startsWith('-.')) s = s.replaceFirst('.', '0.');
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
