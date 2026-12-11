// Tapping an announcement on Home must do what the section's See all does:
// open the announcements and clear the new-announcement dot.
//
// The student tile opened Homework instead, and no role's tile cleared the
// dot, so it stayed red after the announcement was read.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

String _tileClass(String src) {
  final start = src.indexOf('class _DashBroadcastTile');
  expect(start, isNonNegative, reason: 'tile class not found');
  final end = src.indexOf('\nclass ', start + 1);
  return src.substring(start, end == -1 ? src.length : end);
}

void main() {
  const roles = {
    'student': "'\${RouteNames.studentDashboard}/broadcasts'",
    'parent': "'\${RouteNames.parentDashboard}/homework?tab=1'",
    'teacher': "'\${RouteNames.teacherDashboard}/broadcasts'",
  };

  roles.forEach((role, route) {
    group('$role Home announcements', () {
      final src = File('lib/features/$role/screens/dashboard_screen.dart')
          .readAsStringSync();

      test('See all and the tiles share one action', () {
        expect(src, contains('onSeeAll: openAnnouncements,'));
        expect(RegExp(r'_DashBroadcastTile\([^;]*onTap: openAnnouncements')
            .hasMatch(src), isTrue);
      });

      test('that action clears the dot and opens the announcements', () {
        final start = src.indexOf('void openAnnouncements()');
        expect(start, isNonNegative);
        final body = src.substring(start, src.indexOf('\n    }', start));
        expect(body, contains('.notifier).markSeen();'));
        expect(body, contains('context.go($route);'));
      });

      test('the tile navigates only through that action', () {
        final tile = _tileClass(src);
        expect(tile, contains('onTap: onTap,'));
        expect(tile, isNot(contains('context.go(')));
      });
    });
  });
}
