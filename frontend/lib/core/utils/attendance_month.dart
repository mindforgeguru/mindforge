import '../models/attendance.dart';

/// One month of a student's attendance for the month card on the student and
/// parent Attendance screens.
///
/// Attendance is taken per period. The card used to count days, with any
/// present period making the day "Present": a student at 1 of 6 periods
/// showed Present 1, Absent 0, 100%, while the dashboard said 17%. Now the
/// percentage counts periods, the same rule as the dashboard and summary, and
/// a day with both is counted as Partial (the calendar already shows it so).
class AttendanceMonth {
  final int presentDays;
  final int partialDays;
  final int absentDays;
  final int presentPeriods;
  final int totalPeriods;

  const AttendanceMonth({
    required this.presentDays,
    required this.partialDays,
    required this.absentDays,
    required this.presentPeriods,
    required this.totalPeriods,
  });

  int get totalDays => presentDays + partialDays + absentDays;

  /// Share of periods attended, 0–100.
  double get percentage =>
      totalPeriods == 0 ? 0.0 : presentPeriods / totalPeriods * 100;

  factory AttendanceMonth.of(List<AttendanceModel> records, DateTime month) {
    final byDay = <String, List<bool>>{};
    for (final r in records) {
      if (r.date.year != month.year || r.date.month != month.month) continue;
      final key = '${r.date.year}-${r.date.month}-${r.date.day}';
      byDay.putIfAbsent(key, () => []).add(r.isPresent);
    }
    var present = 0, partial = 0, absent = 0, presentPeriods = 0, total = 0;
    for (final marks in byDay.values) {
      final here = marks.where((p) => p).length;
      presentPeriods += here;
      total += marks.length;
      if (here == marks.length) {
        present++;
      } else if (here == 0) {
        absent++;
      } else {
        partial++;
      }
    }
    return AttendanceMonth(
      presentDays: present,
      partialDays: partial,
      absentDays: absent,
      presentPeriods: presentPeriods,
      totalPeriods: total,
    );
  }
}
