import 'package:intl/intl.dart';

import '../models/homework.dart';
import 'school_time.dart';

/// The date a Home "Recent Homework" row shows.
///
/// The rows showed the day the homework was posted, unlabeled and in the
/// accent colour, where a student reads a due date: a project due on 21 Dec
/// read "11 Dec". They now say when it is due, as the Homework screen does,
/// and only homework due soon keeps the highlight. Homework with no due date
/// says when it was set.
({String label, bool dueSoon}) homeworkRowDate(HomeworkModel hw) {
  final due = hw.dueDate;
  if (due == null) {
    return (
      label: 'Set ${DateFormat('d MMM').format(hw.createdAt)}',
      dueSoon: false,
    );
  }
  return (
    label: schoolDaysUntil(due) == 0
        ? 'Due today'
        : 'Due ${DateFormat('d MMM').format(due)}',
    dueSoon: isDueSoon(due),
  );
}
