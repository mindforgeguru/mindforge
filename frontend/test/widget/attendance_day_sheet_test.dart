// Tapping a marked day on the attendance calendar lists its periods, so a
// Partial day says which period was missed (2026-12-10).
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/attendance.dart';
import 'package:mindforge/core/widgets/attendance_day_sheet.dart';

AttendanceModel _r(int id, String day, int period, String status,
        {int minute = 0}) =>
    AttendanceModel(
        id: id,
        studentId: 1,
        grade: 8,
        period: period,
        date: DateTime.parse(day),
        status: status,
        createdAt: DateTime(2026, 12, 10, 9, minute));

void main() {
  final records = [
    _r(1, '2026-12-09', 1, 'present'),
    _r(2, '2026-12-10', 2, 'absent'),
    _r(3, '2026-12-10', 1, 'present'),
    // P3 marked absent, then corrected to present: the latest one counts.
    _r(4, '2026-12-10', 3, 'absent', minute: 1),
    _r(5, '2026-12-10', 3, 'present', minute: 5),
  ];

  test('only that day, one row per period, in order, latest mark wins', () {
    final day = attendanceOnDay(records, DateTime(2026, 12, 10));
    expect(day.map((r) => (r.period, r.status)), [
      (1, 'present'),
      (2, 'absent'),
      (3, 'present'),
    ]);
    expect(attendanceOnDay(records, DateTime(2026, 12, 11)), isEmpty);
  });

  testWidgets('tapping a Partial day shows which period was missed',
      (tester) async {
    tester.view.physicalSize = const Size(375, 667);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: Builder(
          builder: (context) => TextButton(
            onPressed: () => showAttendanceDaySheet(
                context, DateTime(2026, 12, 10), records),
            child: const Text('10'),
          ),
        ),
      ),
    ));
    await tester.tap(find.text('10'));
    await tester.pumpAndSettle();

    expect(find.text('Thursday, 10 December 2026'), findsOneWidget);
    expect(find.text('Present for 2 of 3 periods'), findsOneWidget);
    expect(find.text('Period 2'), findsOneWidget);
    expect(find.text('Absent'), findsOneWidget);
    expect(find.text('Present'), findsNWidgets(2));
    expect(tester.takeException(), isNull);
  });

  for (final role in ['student', 'parent']) {
    test('$role Attendance calendar opens the day sheet', () {
      final src = File('lib/features/$role/screens/attendance_screen.dart')
          .readAsStringSync();
      expect(src, contains('showAttendanceDaySheet(context, date, records)'));
      expect(src, contains('button: onTap != null'));
    });
  }
}
