// Home's "Recent Homework" rows showed the day the homework was posted,
// unlabeled and highlighted, where a student reads a due date (iPhone SE,
// 2026-12-11): a project due on 21 Dec read "11 Dec". They now show the due
// date, as the Homework screen does.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:intl/intl.dart';
import 'package:mindforge/core/models/homework.dart';
import 'package:mindforge/core/utils/homework_row_date.dart';
import 'package:mindforge/core/utils/school_time.dart';

HomeworkModel _hw({DateTime? due, required DateTime posted}) => HomeworkModel(
      id: 1,
      teacherId: 2,
      grade: 8,
      subject: 'Physics',
      title: 'Project',
      homeworkType: 'written',
      dueDate: due,
      createdAt: posted,
    );

void main() {
  final n = schoolNow();
  final today = DateTime(n.year, n.month, n.day);
  final posted = today.subtract(const Duration(days: 3));
  String dMon(DateTime d) => DateFormat('d MMM').format(d);

  test('due today', () {
    final r = homeworkRowDate(_hw(due: today, posted: posted));
    expect(r.label, 'Due today');
    expect(r.dueSoon, isTrue);
  });

  test('due tomorrow shows its date and stays highlighted', () {
    final due = today.add(const Duration(days: 1));
    final r = homeworkRowDate(_hw(due: due, posted: posted));
    expect(r.label, 'Due ${dMon(due)}');
    expect(r.dueSoon, isTrue);
  });

  test('due in ten days shows the due date, not the posted date', () {
    final due = today.add(const Duration(days: 10));
    final r = homeworkRowDate(_hw(due: due, posted: posted));
    expect(r.label, 'Due ${dMon(due)}');
    expect(r.label, isNot(contains(dMon(posted))));
    expect(r.dueSoon, isFalse);
  });

  test('no due date says when it was set', () {
    final r = homeworkRowDate(_hw(posted: posted));
    expect(r.label, 'Set ${dMon(posted)}');
    expect(r.dueSoon, isFalse);
  });

  test('every Home homework row uses it', () {
    for (final role in ['student', 'parent', 'teacher']) {
      final src = File('lib/features/$role/screens/dashboard_screen.dart')
          .readAsStringSync();
      final start = src.indexOf('class _DashHomeworkTile');
      final end = src.indexOf('\nclass ', start + 1);
      final tile = src.substring(start, end == -1 ? src.length : end);
      expect(tile, contains('homeworkRowDate(hw).label'), reason: role);
      expect(tile, isNot(contains('format(hw.createdAt)')), reason: role);
    }
  });
}
