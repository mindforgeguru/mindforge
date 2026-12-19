import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

// In a browser, Dart's shifts work on 32 bits: `1 << 32` is 0. The payment
// form passed it to Random().nextInt, which threw before anything was sent, so
// "Record Payment" hung on "Saving…" on the web only. These tests run on the
// Dart VM, where it is fine, so look for the pattern instead (QA 2026-12-19).
void main() {
  test('no shift of 31 bits or more in lib', () {
    final shift = RegExp(r'<<\s*(\d+)');
    final bad = [
      for (final f in Directory('lib').listSync(recursive: true))
        if (f is File && f.path.endsWith('.dart'))
          for (final (i, line) in f.readAsLinesSync().indexed)
            if (!line.trimLeft().startsWith('//'))
              for (final m in shift.allMatches(line))
                if (int.parse(m[1]!) >= 31) '${f.path}:${i + 1}'
    ];
    expect(bad, isEmpty);
  });
}
