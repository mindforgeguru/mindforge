// Timetable comments are shown whole on the Timetable screens (2026-12-10):
// one line cut a 300-character note to "Bring the practical notebook and
// the c…" with no way to read the rest. (The dashboards' compact cards keep
// one line; the Timetable screen is where the whole note is read.)
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// Every `Text(slot.comment!, ...)` call in [path], each up to its closing
/// paren. (The teacher file has two: My Timetable and Full Timetable.)
List<String> _commentTexts(String path) {
  final src = File(path).readAsStringSync();
  final found = <String>[];
  var start = src.indexOf('slot.comment!,');
  while (start != -1) {
    final open = src.lastIndexOf('Text(', start);
    var depth = 0;
    for (var i = open + 4; i < src.length; i++) {
      if (src[i] == '(') depth++;
      if (src[i] == ')' && --depth == 0) {
        found.add(src.substring(open, i + 1));
        break;
      }
    }
    start = src.indexOf('slot.comment!,', start + 1);
  }
  expect(found, isNotEmpty, reason: '$path shows no slot comment');
  return found;
}

void main() {
  for (final role in ['student', 'parent', 'teacher']) {
    test('$role Timetable shows the whole comment', () {
      final texts =
          _commentTexts('lib/features/$role/screens/timetable_screen.dart');
      if (role == 'teacher') expect(texts, hasLength(2));
      for (final text in texts) {
        expect(text, isNot(contains('overflow')));
        expect(text, isNot(contains('maxLines')));
      }
    });
  }
}
