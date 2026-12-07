import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/attendance.dart';
import 'package:mindforge/core/utils/attendance_month.dart';

AttendanceModel _mark(int day, int period, bool present, {int month = 11}) =>
    AttendanceModel(
      id: day * 10 + period,
      studentId: 1,
      grade: 8,
      period: period,
      date: DateTime(2026, month, day),
      status: present ? 'present' : 'absent',
      createdAt: DateTime(2026, month, day),
    );

void main() {
  final nov = DateTime(2026, 11);

  test('a part-day is partial and the percentage counts periods', () {
    // 1 of 6 periods used to show as a Present day at 100%.
    final records = [
      _mark(2, 1, true),
      for (var p = 2; p <= 6; p++) _mark(2, p, false),
    ];
    final m = AttendanceMonth.of(records, nov);
    expect((m.presentDays, m.partialDays, m.absentDays), (0, 1, 0));
    expect(m.percentage, closeTo(16.67, 0.01));
  });

  test('whole days and other months', () {
    final records = [
      _mark(3, 1, true), _mark(3, 2, true),
      _mark(4, 1, false), _mark(4, 2, false),
      _mark(5, 1, true), _mark(5, 2, false),
      _mark(30, 1, false, month: 10),
    ];
    final m = AttendanceMonth.of(records, nov);
    expect((m.presentDays, m.partialDays, m.absentDays), (1, 1, 1));
    expect(m.totalDays, 3);
    expect((m.presentPeriods, m.totalPeriods), (3, 6));
    expect(m.percentage, 50);
  });

  test('an empty month', () {
    final m = AttendanceMonth.of([], nov);
    expect(m.totalDays, 0);
    expect(m.percentage, 0);
  });
}
