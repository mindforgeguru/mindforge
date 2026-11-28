import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/providers/badge_provider.dart';

void main() {
  test('badge seen-times are kept per account', () {
    expect(badgeKeyFor('badge_student_broadcast', 12005),
        isNot(badgeKeyFor('badge_student_broadcast', 12007)));
    expect(badgeKeyFor('badge_student_broadcast', 12005),
        'badge_student_broadcast:12005');
  });

  test('signed out falls back to the bare key', () {
    expect(badgeKeyFor('badge_parent_test', null), 'badge_parent_test');
  });
}
