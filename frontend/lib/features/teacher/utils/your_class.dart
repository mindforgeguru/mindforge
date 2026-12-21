import 'package:intl/intl.dart';

import '../../../core/models/timetable.dart';

// Teacher screens opened on the school's first grade, so a Grade 9 teacher saw
// Grade 8 ("No students to mark", "No homework assigned yet") and picked her
// class by hand on every visit (QA 2026-12-21). They open on hers instead.

/// The class attendance opens on: the teacher's period on now, else her
/// latest one already started today, else her first today. Null when she has
/// no class today. It opened on the school's first grade and period 1, so a
/// Grade 9 teacher got "No students to mark" and picked her class by hand
/// every time (QA 2026-12-21).
({int grade, int period})? yourPeriodNow(
    List<TimetableSlotModel> mine, DateTime now) {
  final today = DateFormat('yyyy-MM-dd').format(now);
  final slots = mine
      .where((s) => s.slotDate == today && !s.isHoliday)
      .toList()
    ..sort((a, b) => a.periodNumber.compareTo(b.periodNumber));
  if (slots.isEmpty) return null;
  final clock =
      '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';
  var pick = slots.first;
  for (final s in slots) {
    final start = s.startTime;
    if (start != null && start.compareTo(clock) <= 0) pick = s;
  }
  return (grade: pick.grade, period: pick.periodNumber);
}

/// The grade a teacher's screens open on: her class today (as
/// [yourPeriodNow]), else the grade she has most periods in this year. Null
/// when she has no timetable; the screen then keeps the school's first grade.
int? yourGrade(List<TimetableSlotModel> mine, DateTime now) {
  final today = yourPeriodNow(mine, now);
  if (today != null) return today.grade;
  final count = <int, int>{};
  for (final s in mine) {
    if (!s.isHoliday) count[s.grade] = (count[s.grade] ?? 0) + 1;
  }
  if (count.isEmpty) return null;
  return (count.entries.toList()
        ..sort((a, b) => b.value != a.value
            ? b.value.compareTo(a.value)
            : a.key.compareTo(b.key)))
      .first
      .key;
}
