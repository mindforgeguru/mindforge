import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/teacher/screens/timetable_screen.dart';

void main() {
  test('a week inside one month', () {
    expect(weekMonthLabel(DateTime(2026, 12, 7)), 'December 2026');
  });
  test('a week across two months names both', () {
    expect(weekMonthLabel(DateTime(2026, 11, 30)), 'Nov – Dec 2026');
  });
  test('a week across two years', () {
    expect(weekMonthLabel(DateTime(2026, 12, 28)), 'Dec 2026 – Jan 2027');
  });
}
