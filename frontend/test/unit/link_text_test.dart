// Homework links are tappable, web links only (2026-12-17).
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/link_text.dart';

void main() {
  List<String?> links(String s) =>
      splitLinks(s).map((p) => p.link?.toString()).whereType<String>().toList();

  test('a form link in a sentence, trailing full stop left out', () {
    final p = splitLinks('Take the test at https://forms.gle/AbC123. Due Friday.');
    expect(p.map((e) => e.text).join(), 'Take the test at https://forms.gle/AbC123. Due Friday.');
    expect(links('Take the test at https://forms.gle/AbC123. Due Friday.'),
        ['https://forms.gle/AbC123']);
  });

  test('query strings, brackets and Hindi around links', () {
    expect(links('(see https://x.org/q?a=1&b=2) और http://y.in/p'),
        ['https://x.org/q?a=1&b=2', 'http://y.in/p']);
  });

  test('no other scheme becomes a link', () {
    for (final s in [
      'javascript:alert(1)', 'file:///etc/passwd', 'intent://x#Intent;end',
      'tel:12345', 'www.example.com', 'https://', 'mailto:a@b.c',
    ]) {
      expect(links(s), isEmpty, reason: s);
      expect(splitLinks(s).map((e) => e.text).join(), s);
    }
  });

  testWidgets('renders selectable, with the link styled', (t) async {
    await t.pumpWidget(const MaterialApp(
        home: Scaffold(body: LinkText('Open https://forms.gle/x now'))));
    expect(find.byType(SelectableText), findsOneWidget);
    expect(find.textContaining('forms.gle', findRichText: true), findsOneWidget);
  });
}
