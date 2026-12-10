// The teacher's Homework Status screen says which homework it is
// (2026-12-10): it had only an id, so with two assignments for one grade
// the teacher couldn't tell which they were marking.
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/homework.dart';

HomeworkCompletionsResponse _parse(Map<String, dynamic> extra) =>
    HomeworkCompletionsResponse.fromJson({
      'attendance_date': '2026-12-10',
      'attendance_recorded': true,
      'students': <dynamic>[],
      ...extra,
    });

void main() {
  test('subject and title make the heading', () {
    expect(
        _parse({'subject': 'Mathematics', 'title': 'Exercise 4.2'}).heading,
        'Mathematics · Exercise 4.2');
  });
  test('an older server without them gives no heading', () {
    expect(_parse({}).heading, isNull);
  });
  test('blank parts are left out', () {
    expect(_parse({'subject': 'English 1', 'title': '  '}).heading,
        'English 1');
  });
}
