// A whole-day holiday on the teacher's Full Timetable (and, since the next
// round, the student's and parent's Timetable) is shown as a holiday
// banner, not a "P1 · Holiday" period tile that reads as if only P1 were off
// (2026-12-10).
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/timetable.dart';

TimetableSlotModel _slot(int p, {bool holiday = false, String? comment}) =>
    TimetableSlotModel(
        id: p,
        grade: 8,
        slotDate: '2026-12-11',
        periodNumber: p,
        subject: holiday ? '' : 'Maths',
        isHoliday: holiday,
        comment: comment);

void main() {
  test('holiday marker → banner with its reason', () {
    expect(
        fullDayHolidayReason(
            [_slot(1, holiday: true, comment: ' Annual Sports Day ')]),
        'Annual Sports Day');
  });

  test('holiday with no reason → banner with the default text', () {
    expect(fullDayHolidayReason([_slot(1, holiday: true)]), '');
  });

  test('a school day, or one with any lesson, keeps its period tiles', () {
    expect(fullDayHolidayReason([_slot(1), _slot(2)]), isNull);
    expect(fullDayHolidayReason([_slot(1, holiday: true), _slot(2)]), isNull);
    expect(fullDayHolidayReason([]), isNull);
  });

  for (final role in ['teacher', 'student', 'parent']) {
    test('$role Timetable shows a holiday day as a HolidayBanner', () {
      final src = File('lib/features/$role/screens/timetable_screen.dart')
          .readAsStringSync();
      expect(src, contains('fullDayHolidayReason('));
      expect(src, contains('HolidayBanner('));
    });
  }
}
