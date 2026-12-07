import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/test.dart';

// The server says when a paper's questions are locked (a student started it,
// or a mark is saved), so the editor shows them read-only instead of refusing
// only at Save (7 Dec 2026).
Map<String, dynamic> _json(Map<String, dynamic> extra) => {
      'id': 1,
      'title': 'Paper',
      'teacher_id': 2,
      'grade': 8,
      'subject': 'Mathematics',
      'test_type': 'offline',
      'total_marks': 50,
      'is_published': true,
      'created_at': '2026-12-07T10:00:00Z',
      ...extra,
    };

void main() {
  test('reads the lock', () {
    expect(TestModel.fromJson(_json({'questions_locked': true})).questionsLocked, isTrue);
  });

  test('an older server without the field leaves it unlocked', () {
    expect(TestModel.fromJson(_json({})).questionsLocked, isFalse);
  });
}
