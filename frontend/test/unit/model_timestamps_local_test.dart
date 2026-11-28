import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/fees.dart';
import 'package:mindforge/core/models/homework.dart';

// The server sends UTC with a "Z". DateFormat prints a UTC DateTime as-is, so
// a payment at 01:30 IST on 28 Nov showed "27 Nov". Models convert at parse.
void main() {
  test('payment time is local, the same instant', () {
    final p = FeePaymentModel.fromJson({
      'id': 1, 'student_id': 2, 'amount': 1, 'paid_at': '2026-11-27T20:00:00Z',
    });
    expect(p.paidAt.isUtc, isFalse);
    expect(p.paidAt.toUtc(), DateTime.utc(2026, 11, 27, 20));
  });

  test('homework created_at is local; due_date stays a plain date', () {
    final h = HomeworkModel.fromJson({
      'id': 1, 'teacher_id': 2, 'grade': 8, 'subject': 'Mathematics',
      'title': 't', 'homework_type': 'written',
      'created_at': '2026-11-27T20:00:00Z', 'due_date': '2026-11-30',
    });
    expect(h.createdAt.isUtc, isFalse);
    expect(h.dueDate, DateTime(2026, 11, 30));
  });
}
