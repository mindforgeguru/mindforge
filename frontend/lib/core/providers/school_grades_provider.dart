import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../utils/constants.dart';
import 'school_logo_provider.dart';

/// The grades the signed-in user's school teaches (#5), falling back to every
/// supported grade until the school list has loaded (or for the owner).
final schoolGradesProvider = Provider<List<int>>((ref) {
  final school = ref.watch(currentSchoolProvider).valueOrNull;
  return gradesOffered(school);
});

/// A school's `grades_offered` from the public school list.
List<int> gradesOffered(Map<String, dynamic>? school) {
  final raw = school?['grades_offered'];
  if (raw is! List || raw.isEmpty) return AppConstants.grades;
  return [for (final g in raw) (g as num).toInt()]..sort();
}

/// The grade a screen starts on: the one already chosen if the school offers
/// it, else the school's first grade. Screens used to start on Grade 8, so a
/// teacher at a school with only Grades 9 and 10 opened Attendance on a
/// "Grade 8" with no students in it.
int startingGrade(List<int> offered, int? chosen) =>
    chosen != null && offered.contains(chosen) ? chosen : offered.first;

/// The grades a picker lists: the school's, plus [keep] when it's already
/// selected but no longer offered — a dropdown asserts on a value it has no
/// item for, and old records should still show their grade.
List<int> pickableGrades(List<int> offered, {int? keep}) =>
    keep == null || offered.contains(keep)
        ? offered
        : ([...offered, keep]..sort());
