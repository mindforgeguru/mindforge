// Knowledge Base: one tap on the bin deleted an old paper, chapter or
// syllabus at once, file and all, with no undo (iPhone SE, 2026-12-11:
// "Friction" vanished on a single tap). Presentations already asked first.
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/teacher/screens/database_screen.dart';
import '../helpers/hold.dart';

Future<bool?> _ask(WidgetTester tester, String button) async {
  bool? result;
  await tester.pumpWidget(MaterialApp(
    home: Builder(
      builder: (context) => TextButton(
        onPressed: () async =>
            result = await confirmKnowledgeDelete(context, 'Friction'),
        child: const Text('bin'),
      ),
    ),
  ));
  await tester.tap(find.text('bin'));
  await tester.pumpAndSettle();
  expect(find.textContaining('"Friction" will be permanently deleted'),
      findsOneWidget);
  if (button == 'Delete') {
    await holdToConfirm(tester, button);
  } else {
    await tester.tap(find.text(button));
  }
  await tester.pumpAndSettle();
  return result;
}

void main() {
  testWidgets('Cancel keeps it', (tester) async {
    expect(await _ask(tester, 'Cancel'), isFalse);
  });

  testWidgets('Delete confirms', (tester) async {
    expect(await _ask(tester, 'Delete'), isTrue);
  });

  test('old papers, chapters and syllabi all ask before deleting', () {
    final src = File('lib/features/teacher/screens/database_screen.dart')
        .readAsStringSync();
    final bodies = RegExp(r'Future<void> _delete\(int id, String label\) async \{')
        .allMatches(src)
        .map((m) => src.substring(m.end, src.indexOf('\n  }\n', m.end)))
        .toList();
    expect(bodies, hasLength(3));
    for (final b in bodies) {
      final ask = b.indexOf('confirmKnowledgeDelete(');
      final call = b.indexOf('apiClientProvider');
      expect(ask, greaterThanOrEqualTo(0));
      expect(ask, lessThan(call), reason: 'must ask before calling the server');
    }
    expect(RegExp(r'_delete\(int id\)').hasMatch(src), isFalse);
  });
}
