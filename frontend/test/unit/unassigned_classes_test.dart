import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/timetable.dart';
import 'package:mindforge/core/utils/unassigned_classes.dart';

TimetableSlotModel slot({String? teacher, bool holiday = false}) =>
    TimetableSlotModel.fromJson({
      'id': 1, 'grade': 9, 'slot_date': '2026-12-14', 'period_number': 2,
      'subject': 'Mathematics', 'teacher_username': teacher,
      'is_holiday': holiday,
    });

void main() {
  test('a class without a teacher name is unassigned; holidays never are', () {
    expect(isUnassignedSlot(slot()), isTrue);
    expect(isUnassignedSlot(slot(teacher: 'ms_rao')), isFalse);
    expect(isUnassignedSlot(slot(holiday: true)), isFalse);
  });

  test('warning only when the teacher has upcoming classes', () {
    expect(upcomingClassesWarning('ms_rao', 0), isNull);
    expect(upcomingClassesWarning('ms_rao', 1), contains('1 upcoming class on'));
    final w = upcomingClassesWarning('ms_rao', 12)!;
    expect(w, contains('ms_rao still has 12 upcoming classes'));
    expect(w, contains(noTeacherLabel));
  });
}
