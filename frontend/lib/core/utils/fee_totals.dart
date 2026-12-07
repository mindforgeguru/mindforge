/// Totals for the admin's fee summary chips, from the server's per-student
/// summaries (`total_fee`, `total_paid`, `balance_due`).
///
/// The balance is the sum of each student's balance due, never a student's
/// overpayment set against someone else's dues.
({double fee, double paid, double due}) feeTotals(
    Iterable<Map<String, dynamic>> summaries) {
  var fee = 0.0, paid = 0.0, due = 0.0;
  for (final s in summaries) {
    fee += (s['total_fee'] as num).toDouble();
    paid += (s['total_paid'] as num).toDouble();
    due += (s['balance_due'] as num).toDouble();
  }
  return (fee: fee, paid: paid, due: due);
}
