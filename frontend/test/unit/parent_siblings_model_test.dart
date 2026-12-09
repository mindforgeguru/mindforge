// A parent may have several children. The admin screens showed one, and
// clearing that one field unlinked every child.
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/models/user.dart';

Map<String, dynamic> _parent(Map<String, dynamic> extra) => {
      'id': 1,
      'username': 'qafam_par',
      'role': 'parent',
      'is_active': true,
      'is_approved': true,
      'created_at': '2026-12-08T00:00:00Z',
      ...extra,
    };

void main() {
  test('every linked student is kept', () {
    final u = UserModel.fromJson(_parent({
      'student_username': 'qafam_a',
      'student_usernames': ['qafam_a', 'qafam_b'],
    }));
    expect(u.studentUsernames, ['qafam_a', 'qafam_b']);
  });

  test('an older server with one student still lists it', () {
    final u = UserModel.fromJson(_parent({'student_username': 'qafam_a'}));
    expect(u.studentUsernames, ['qafam_a']);
  });

  test('no student linked is an empty list', () {
    expect(UserModel.fromJson(_parent({})).studentUsernames, isEmpty);
  });
}
