import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/a11y.dart';

void main() {
  test('a calendar day is read with its date and state', () {
    final d = DateTime(2026, 12, 4);
    expect(calendarDayLabel(d), 'Friday 4 December');
    expect(calendarDayLabel(d, today: true, selected: true, status: 'absent'),
        'Friday 4 December, today, selected, absent');
  });
}
