import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/year_options.dart';

void main() {
  test('lists the school years, newest first, without repeats', () {
    expect(yearMenuOptions(['2029-30', '2026-27', '2026-27'], '2029-30'),
        ['2029-30', '2026-27']);
  });

  test('a current year ahead of the calendar is offered', () {
    expect(yearMenuOptions(['2027-28', '2026-27'], '2027-28'),
        ['2027-28', '2026-27']);
  });

  test('the selected year is always an item', () {
    expect(yearMenuOptions(['2026-27'], '2025-26'), ['2025-26', '2026-27']);
    expect(yearMenuOptions(const [], '2027-28'), ['2027-28']);
  });

  test('nothing loaded and nothing selected falls back to the calendar', () {
    expect(yearMenuOptions(const [], '', now: DateTime(2026, 12, 1)),
        ['2026-27']);
  });

  test('January to March belong to the year that began last April', () {
    expect(schoolYearLabel(DateTime(2026, 12, 31)), '2026-27');
    expect(schoolYearLabel(DateTime(2027, 1, 1)), '2026-27');
    expect(schoolYearLabel(DateTime(2027, 3, 31)), '2026-27');
    expect(schoolYearLabel(DateTime(2027, 4, 1)), '2027-28');
  });
}
