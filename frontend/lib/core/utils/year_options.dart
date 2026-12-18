/// The label ("2026-27") used before the school's years load. School years run
/// April to March, so January 2027 is still 2026-27 (same rule as the server's
/// year_label.py).
String schoolYearLabel([DateTime? now]) {
  final d = now ?? DateTime.now();
  final y = d.month >= 4 ? d.year : d.year - 1;
  return '$y-${(y + 1).toString().substring(2)}';
}

/// The labels for an academic-year menu (Fees, Reports).
///
/// The menu used to offer the last few calendar years. A school whose current
/// year ran ahead of the calendar (closing a year twice in one calendar year
/// gives "2027-28" in 2026) then had a selected value that wasn't an item, and
/// DropdownButton threw — the whole Reports screen was replaced by the error.
/// Two years sharing a label (older schools have two "2026-27") threw the same
/// way, as two items with one value.
///
/// So: the school's own labels, newest first as the server sends them, without
/// repeats, and always including [selected]. Falls back to today's school year
/// when the school's years haven't loaded.
List<String> yearMenuOptions(Iterable<String> schoolYears, String selected,
    {DateTime? now}) {
  final out = <String>[];
  for (final y in schoolYears) {
    if (y.isNotEmpty && !out.contains(y)) out.add(y);
  }
  if (selected.isNotEmpty && !out.contains(selected)) out.insert(0, selected);
  if (out.isEmpty) out.add(schoolYearLabel(now));
  return out;
}
