/// Marks as a person writes them: 7, 7.5, 7.25. Never 7.0, and never rounded:
/// 7.5 out of 10 was shown to students as "8/10".
String fmtMarks(num marks) {
  final s = marks.toStringAsFixed(2);
  return s.replaceFirst(RegExp(r'\.?0+$'), '');
}
