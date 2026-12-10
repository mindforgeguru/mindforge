// Timetable comments are shown whole on the Timetable screens (2026-12-10):
// one line cut a 300-character note to "Bring the practical notebook and
// the c…" with no way to read the rest. (The dashboards' compact cards keep
// one line; the Timetable screen is where the whole note is read.)
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// The `Text(slot.comment!, ...)` call in [path], up to its closing paren.
String _commentText(String path) {
  final src = File(path).readAsStringSync();
  final start = src.indexOf('slot.comment!,');
  expect(start, isNot(-1), reason: '$path shows no slot comment');
  final open = src.lastIndexOf('Text(', start);
  var depth = 0;
  for (var i = open + 4; i < src.length; i++) {
    if (src[i] == '(') depth++;
    if (src[i] == ')' && --depth == 0) return src.substring(open, i + 1);
  }
  fail('unbalanced Text( in $path');
}

void main() {
  for (final role in ['student', 'parent', 'teacher']) {
    test('$role Timetable shows the whole comment', () {
      final text =
          _commentText('lib/features/$role/screens/timetable_screen.dart');
      expect(text, isNot(contains('overflow')));
      expect(text, isNot(contains('maxLines')));
    });
  }
}
