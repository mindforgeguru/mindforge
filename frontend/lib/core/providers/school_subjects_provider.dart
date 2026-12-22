import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../utils/constants.dart';
import 'school_logo_provider.dart';

/// A subject the school teaches and the grades that study it. The admin sets
/// the list (Timetable Configuration → Subjects); everyone else picks from it.
class SchoolSubject {
  final String name;
  final List<int> grades;
  const SchoolSubject(this.name, this.grades);

  Map<String, dynamic> toJson() => {'name': name, 'grades': grades};
}

/// The signed-in user's school's subjects, falling back to the app's own for
/// every grade until the school has loaded (or from an older server).
final schoolSubjectsProvider = Provider<List<SchoolSubject>>(
    (ref) => subjectsOffered(ref.watch(currentSchoolProvider).valueOrNull));

/// A school's `subjects` from the public school list, each name once: a
/// dropdown asserts on two items with the same value.
List<SchoolSubject> subjectsOffered(Map<String, dynamic>? school) {
  final raw = school?['subjects'];
  if (raw is! List || raw.isEmpty) {
    return [
      for (final s in AppConstants.subjects) SchoolSubject(s, AppConstants.grades)
    ];
  }
  final seen = <String>{};
  return [
    for (final s in raw.cast<Map>())
      if (seen.add(s['name'] as String))
        SchoolSubject(s['name'] as String,
            [for (final g in s['grades'] as List) (g as num).toInt()])
  ];
}

/// Subject names for [grade], or all of them while no grade is chosen.
List<String> subjectNames(List<SchoolSubject> subjects, {int? grade}) => [
      for (final s in subjects)
        if (grade == null || s.grades.contains(grade)) s.name
    ];

/// What a picker lists: [names], plus [keep] when it's already selected but no
/// longer on the list, since a dropdown asserts on a value it has no item for.
List<String> pickableSubjects(List<String> names, {String? keep}) =>
    keep == null || keep.isEmpty || names.contains(keep) ? names : [keep, ...names];

/// [subject] if [grade] studies it, else null: the choice to keep after the
/// grade changes.
String? subjectForGrade(List<SchoolSubject> subjects, String? subject, int? grade) =>
    subjectNames(subjects, grade: grade).contains(subject) ? subject : null;
