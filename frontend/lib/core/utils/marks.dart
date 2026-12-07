/// Marks as a person writes them: 7, 7.5, 7.25. Never 7.0, and never rounded:
/// 7.5 out of 10 was shown to students as "8/10".
String fmtMarks(num marks) {
  final s = marks.toStringAsFixed(2);
  return s.replaceFirst(RegExp(r'\.?0+$'), '');
}

/// A set of marks as one percentage: total obtained over total possible, the
/// rule the admin's marks report uses, so a 50-mark test counts more than a
/// 10-mark quiz. The app used to average each test's percentage, so the same
/// student's Physics read 70.1% in the app and 61.9% on the report.
/// Missed tests are 0-mark rows and count like any other.
double marksPercent(Iterable<({double obtained, double max})> marks) {
  var got = 0.0, outOf = 0.0;
  for (final m in marks) {
    got += m.obtained;
    outOf += m.max;
  }
  return outOf > 0 ? got / outOf * 100 : 0.0;
}
