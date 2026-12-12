import '../models/timetable.dart';

/// Shown on a class that has no teacher: never assigned, or its teacher was
/// deactivated or removed (the server drops a departed teacher's name from
/// today's and later classes). QA 2026-12-12: such classes looked like any
/// other class, so nobody noticed until the period came.
const noTeacherLabel = 'No teacher assigned';

bool isUnassignedSlot(TimetableSlotModel slot) =>
    !slot.isHoliday && slot.teacherUsername == null;

/// The admin's warning before deactivating or removing a teacher, or null
/// when they have no upcoming classes.
String? upcomingClassesWarning(String username, int count) {
  if (count <= 0) return null;
  final classes = count == 1 ? '1 upcoming class' : '$count upcoming classes';
  return '$username still has $classes on the timetable. They will show '
      '"$noTeacherLabel" until a teacher takes them over in the teachers\' '
      'Timetable screen.';
}
