import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../models/attendance.dart';
import '../theme/app_theme.dart';

// A Partial day on the attendance calendar didn't say which period was
// missed, and days couldn't be tapped (2026-12-10). Tapping a marked day now
// lists its periods. Shared by the student and parent Attendance screens.

/// [records] marked on [day], one per period (the latest if a period was
/// re-marked), in period order.
List<AttendanceModel> attendanceOnDay(
    List<AttendanceModel> records, DateTime day) {
  final byPeriod = <int, AttendanceModel>{};
  for (final r in records) {
    if (r.date.year != day.year ||
        r.date.month != day.month ||
        r.date.day != day.day) {
      continue;
    }
    final seen = byPeriod[r.period];
    if (seen == null || r.createdAt.isAfter(seen.createdAt)) {
      byPeriod[r.period] = r;
    }
  }
  return byPeriod.values.toList()
    ..sort((a, b) => a.period.compareTo(b.period));
}

/// Opens the sheet for [day] when it has any marks; does nothing otherwise.
Future<void> showAttendanceDaySheet(
    BuildContext context, DateTime day, List<AttendanceModel> records) async {
  final dayRecords = attendanceOnDay(records, day);
  if (dayRecords.isEmpty) return;
  await showModalBottomSheet<void>(
    context: context,
    useRootNavigator: true,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (_) => AttendanceDaySheet(day: day, records: dayRecords),
  );
}

class AttendanceDaySheet extends StatelessWidget {
  final DateTime day;

  /// Already narrowed to [day] by [attendanceOnDay].
  final List<AttendanceModel> records;

  const AttendanceDaySheet(
      {super.key, required this.day, required this.records});

  @override
  Widget build(BuildContext context) {
    final present = records.where((r) => r.isPresent).length;
    return SafeArea(
      child: ConstrainedBox(
        constraints: BoxConstraints(
            maxHeight: MediaQuery.sizeOf(context).height * 0.7),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(DateFormat('EEEE, d MMMM yyyy').format(day),
                  style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                      color: AppColors.textPrimary)),
              const SizedBox(height: 2),
              Text('Present for $present of ${records.length} '
                  '${records.length == 1 ? 'period' : 'periods'}',
                  key: const Key('attendance-day-summary'),
                  style: const TextStyle(
                      fontSize: 13, color: AppColors.textMuted)),
              const SizedBox(height: 12),
              Flexible(
                child: ListView(
                  shrinkWrap: true,
                  children: [
                    for (final r in records) _PeriodRow(record: r),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _PeriodRow extends StatelessWidget {
  final AttendanceModel record;
  const _PeriodRow({required this.record});

  @override
  Widget build(BuildContext context) {
    final present = record.isPresent;
    final color = present ? AppColors.success : AppColors.error;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          CircleAvatar(
            radius: 16,
            backgroundColor: AppColors.primary.withValues(alpha: 0.10),
            child: Text('P${record.period}',
                style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primary)),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text('Period ${record.period}',
                style: const TextStyle(
                    fontSize: 14, color: AppColors.textPrimary)),
          ),
          Icon(present ? Icons.check_circle : Icons.cancel,
              size: 18, color: color),
          const SizedBox(width: 6),
          Text(present ? 'Present' : 'Absent',
              style: TextStyle(
                  fontSize: 14, fontWeight: FontWeight.w600, color: color)),
        ],
      ),
    );
  }
}
