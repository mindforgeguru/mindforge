import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/xp.dart';

Map<String, dynamic> _row(int id, int rank) => {
      'student_id': id,
      'username': 's$id',
      'profile_pic_url': null,
      'grade': 8,
      'total_xp': 15,
      'current_level': 1,
      'rank': rank,
    };

void main() {
  test('parses the viewer row sent below the cut-off', () {
    final r = LeaderboardResponse.fromJson({
      'scope': 'class',
      'entries': [_row(1, 1), _row(2, 2), _row(3, 2)],
      'me': _row(9, 57),
    });
    expect(r.entries.map((e) => e.rank), [1, 2, 2]);
    expect(r.me?.studentId, 9);
    expect(r.me?.rank, 57);
  });

  test('me is optional (older servers, non-students)', () {
    final r = LeaderboardResponse.fromJson({'scope': 'school', 'entries': []});
    expect(r.me, isNull);
    final r2 = LeaderboardResponse.fromJson(
        {'scope': 'school', 'entries': [], 'me': null});
    expect(r2.me, isNull);
  });
}
