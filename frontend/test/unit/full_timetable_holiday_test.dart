// A whole-day holiday on the teacher's Full Timetable is shown as a holiday
// banner, not a "P1 · Holiday" period tile that reads as if only P1 were off
// (2026-12-10).
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/timetable.dart';
import 'package:mindforge/features/teacher/screens/timetable_screen.dart';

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
}
