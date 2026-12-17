// A drop-down showing a name or subject must set isExpanded: without it a
// 100-character username (no spaces) overflowed a phone by 1,300 px
// (2026-12-17). This reads the source, so a new screen is covered too.
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

void main() {
  test('drop-downs of names and subjects set isExpanded', () {
    final missing = <String>[];
    final start = RegExp(r'\bDropdownButton(FormField)?(<[^>(]*>)?\(');
    for (final f in Directory('lib').listSync(recursive: true)) {
      if (f is! File || !f.path.endsWith('.dart')) continue;
      final s = f.readAsStringSync();
      for (final m in start.allMatches(s)) {
        var i = m.end, depth = 1;
        while (depth > 0 && i < s.length) {
          if (s[i] == '(') depth++;
          if (s[i] == ')') depth--;
          i++;
        }
        final body = s.substring(m.start, i);
        final userText = RegExp(r"username|child: Text\(s\)|child: Text\(subject")
            .hasMatch(body);
        if (userText && !body.contains('isExpanded')) {
          missing.add('${f.path}:${'\n'.allMatches(s.substring(0, m.start)).length + 1}');
        }
      }
    }
    expect(missing, isEmpty);
  });
}
