// Homework links are tappable, web links only (2026-12-17).
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/link_text.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';
import 'package:url_launcher_platform_interface/link.dart';
import 'package:url_launcher_platform_interface/url_launcher_platform_interface.dart';

void main() {
  tapTests();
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

class _FakeLauncher extends UrlLauncherPlatform with MockPlatformInterfaceMixin {
  final opened = <String>[];
  PreferredLaunchMode? mode;
  @override
  LinkDelegate? get linkDelegate => null;
  @override
  Future<bool> canLaunch(String url) async => true;
  @override
  Future<bool> launchUrl(String url, LaunchOptions options) async {
    opened.add(url);
    mode = options.mode;
    return true;
  }
}

void tapTests() {
  testWidgets('tapping the link opens it in the browser; plain text does not',
      (t) async {
    final fake = _FakeLauncher();
    UrlLauncherPlatform.instance = fake;
    await t.pumpWidget(const MaterialApp(home: Scaffold(
        body: LinkText('Take it at https://forms.gle/AbC123. Due Friday.'))));
    final spans = <TextSpan>[];
    t.widget<SelectableText>(find.byType(SelectableText)).textSpan!
        .visitChildren((s) { if (s is TextSpan && s.text != null) spans.add(s); return true; });
    final plain = spans.where((s) => s.text!.contains('Due Friday')).single;
    expect(plain.recognizer, isNull);
    final link = spans.where((s) => s.text == 'https://forms.gle/AbC123').single;
    (link.recognizer! as TapGestureRecognizer).onTap!();
    await t.pump();
    expect(fake.opened, ['https://forms.gle/AbC123']);
    expect(fake.mode, PreferredLaunchMode.externalApplication);
  });
}
