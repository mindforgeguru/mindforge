/// The school's calendar and clock (IST, UTC+5:30), whatever the phone's
/// timezone is.
///
/// Dashboards asked the server for "today" by the phone's own date. For a
/// parent abroad (8 PM in New York is already the next morning in India) that
/// showed yesterday's timetable and homework as today's. The server answers in
/// school time (backend `school_time.py`), so the app must ask in school time
/// too. There is no per-school timezone yet; when one is added, thread it
/// through here and in the backend helper.
library;

const Duration _schoolOffset = Duration(hours: 5, minutes: 30);

/// The current school wall-clock time, as a plain DateTime whose
/// year/month/day/hour/minute are IST. Use it for "what day / which period is
/// it at school", not for measuring elapsed time.
DateTime schoolNow() {
  final t = DateTime.now().toUtc().add(_schoolOffset);
  return DateTime(t.year, t.month, t.day, t.hour, t.minute, t.second,
      t.millisecond);
}

/// How long until one minute past the next school midnight, computed in UTC so
/// the phone's own DST changes can't skew it.
Duration untilNextSchoolDay() {
  final nowUtc = DateTime.now().toUtc();
  final s = nowUtc.add(_schoolOffset);
  final nextUtc =
      DateTime.utc(s.year, s.month, s.day + 1, 0, 1).subtract(_schoolOffset);
  return nextUtc.difference(nowUtc);
}

/// Whole school days from today to [date]'s calendar day: 0 = today,
/// 1 = tomorrow, negative = past. Dates are compared as calendar days in UTC
/// so a DST change on the phone can't make a day 23 hours long.
int schoolDaysUntil(DateTime date) {
  final n = schoolNow();
  final today = DateTime.utc(n.year, n.month, n.day);
  final day = DateTime.utc(date.year, date.month, date.day);
  return day.difference(today).inDays;
}

/// Homework due today, tomorrow or the day after (school calendar).
///
/// Due dates are date-only, so they parse as midnight. The old check
/// `due.isAfter(DateTime.now())` was false all day for homework due today,
/// so the most urgent homework was the one that lost its highlight.
bool isDueSoon(DateTime? due) {
  if (due == null) return false;
  final d = schoolDaysUntil(due);
  return d >= 0 && d <= 2;
}
