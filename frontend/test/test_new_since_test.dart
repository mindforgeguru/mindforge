import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/test.dart';

Map<String, dynamic> _json({String? published}) => {
      'id': 1, 'title': 'T', 'teacher_id': 2, 'grade': 8, 'subject': 'Physics',
      'test_type': 'online', 'total_marks': 3, 'is_published': true,
      'created_at': '2026-12-01T09:00:00Z',
      if (published != null) 'published_at': published,
    };

void main() {
  test('a test is new from when it was published', () {
    final t = TestModel.fromJson(_json(published: '2026-12-04T09:00:00Z'));
    expect(t.newSince.toUtc(), DateTime.utc(2026, 12, 4, 9));
  });
  test('without published_at it falls back to creation', () {
    final t = TestModel.fromJson(_json());
    expect(t.newSince.toUtc(), DateTime.utc(2026, 12, 1, 9));
  });
}
