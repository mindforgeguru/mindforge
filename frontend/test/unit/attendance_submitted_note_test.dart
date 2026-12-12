// The note over attendance already taken said "on 2026-12-12" right under a
// date picker showing "12 Dec 2026" (iPhone SE, 2026-12-12).
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/teacher/screens/attendance_screen.dart';

void main() {
  test('the note gives the date as the picker does', () {
    final note = submittedNote(1, DateTime(2026, 12, 12));
    expect(note, contains('Period 1 on 12 Dec 2026.'));
    expect(note, isNot(contains('2026-12-12')));
  });
}
