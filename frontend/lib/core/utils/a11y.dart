import 'package:intl/intl.dart';

/// What a screen reader says for a day in a calendar. The cells showed only
/// the day number, with today, the selection and attendance in colour alone:
/// VoiceOver read "4", and a colour-blind student couldn't tell present from
/// absent.
String calendarDayLabel(DateTime day,
    {bool today = false, bool selected = false, String? status}) {
  return [
    DateFormat('EEEE d MMMM').format(day),
    if (today) 'today',
    if (selected) 'selected',
    if (status != null && status.isNotEmpty) status,
  ].join(', ');
}
