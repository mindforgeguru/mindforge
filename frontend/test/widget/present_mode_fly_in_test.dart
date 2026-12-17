// Present mode reveals each box of a slide on one click (the slides skill's
// Fly In, 2026-12-17): → / Space / tap reveal the next box, then move on; the
// cover and closing slides show everything at once.
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:mindforge/features/teacher/screens/auto_presentation_view_screen.dart';

final _slides = <Map<String, dynamic>>[
  {'title': 'Cover', 'body_md': '- Grade 10 Computer Science'},
  {
    'title': 'Lists',
    'body_md': '- A list holds many values\n'
        '```\nnums = [1, 2, 3]\nprint(nums[0])\n```\n'
        '```output\n1\n```',
  },
  {'title': 'Thanks', 'body_md': '- See you next class'},
];

double _opacityOf(WidgetTester t, String text) {
  final op = find.ancestor(of: find.textContaining(text), matching: find.byType(AnimatedOpacity));
  return t.widget<AnimatedOpacity>(op.first).opacity;
}

void main() {
  setUpAll(() => GoogleFonts.config.allowRuntimeFetching = false);

  testWidgets('boxes fly in one per click, then the next slide', (t) async {
    await t.pumpWidget(MaterialApp(
      home: FullscreenSlideOverlay(slides: _slides, initialIndex: 1, accentColor: Colors.blue),
    ));
    await t.pumpAndSettle();
    // Title shows, every box starts hidden.
    expect(find.text('Lists'), findsWidgets);
    expect(_opacityOf(t, 'A list holds'), 0);
    expect(_opacityOf(t, 'nums = [1, 2, 3]'), 0);

    await t.sendKeyEvent(LogicalKeyboardKey.space);
    await t.pumpAndSettle();
    expect(_opacityOf(t, 'A list holds'), 1);
    expect(_opacityOf(t, 'nums = [1, 2, 3]'), 0);

    await t.sendKeyEvent(LogicalKeyboardKey.arrowRight); // the program
    await t.pumpAndSettle();
    expect(_opacityOf(t, 'nums = [1, 2, 3]'), 1);

    await t.sendKeyEvent(LogicalKeyboardKey.arrowRight); // its output
    await t.pumpAndSettle();
    expect(find.textContaining('Slide 2 of 3'), findsWidgets);

    await t.sendKeyEvent(LogicalKeyboardKey.arrowRight); // all shown: next slide
    await t.pumpAndSettle();
    expect(find.textContaining('Slide 3 of 3'), findsWidgets);
    // The closing slide shows everything at once.
    expect(_opacityOf(t, 'See you next class'), 1);
  });

  testWidgets('going back shows the slide complete', (t) async {
    await t.pumpWidget(MaterialApp(
      home: FullscreenSlideOverlay(slides: _slides, initialIndex: 2, accentColor: Colors.blue),
    ));
    await t.pumpAndSettle();
    await t.sendKeyEvent(LogicalKeyboardKey.arrowLeft);
    await t.pumpAndSettle();
    expect(_opacityOf(t, 'A list holds'), 1);
    expect(_opacityOf(t, 'nums = [1, 2, 3]'), 1);
  });

  testWidgets('bold, italics and code show as plain words, not "\$1"', (t) async {
    await t.pumpWidget(const MaterialApp(
      home: FullscreenSlideOverlay(
        slides: [
          {'title': 'Cover', 'body_md': '- x'},
          {'title': 'Words', 'body_md': '- **Bold** word, *slanted* and `code`\n- 2 * 3 * 4 = 24'},
          {'title': 'End', 'body_md': '- y'},
        ],
        initialIndex: 1,
        accentColor: Colors.blue,
      ),
    ));
    await t.pumpAndSettle();
    expect(find.text('Bold word, slanted and code'), findsOneWidget);
    expect(find.text('2 * 3 * 4 = 24'), findsOneWidget);
    expect(find.textContaining(r'$1'), findsNothing);
  });

  testWidgets('speaker notes stay off the projector until N is pressed', (t) async {
    await t.pumpWidget(const MaterialApp(
      home: FullscreenSlideOverlay(
        slides: [
          {'title': 'Cover', 'body_md': '- x'},
          {'title': 'MCQ', 'body_md': '- Q: 2 + 2?', 'speaker_notes': 'The answer is 4.'},
          {'title': 'End', 'body_md': '- y'},
        ],
        initialIndex: 1,
        accentColor: Colors.blue,
      ),
    ));
    await t.pumpAndSettle();
    expect(find.text('The answer is 4.'), findsNothing);
    await t.sendKeyEvent(LogicalKeyboardKey.keyN);
    await t.pumpAndSettle();
    expect(find.text('The answer is 4.'), findsOneWidget);
    await t.tap(find.byTooltip('Hide speaker notes (N)'));
    await t.pumpAndSettle();
    expect(find.text('The answer is 4.'), findsNothing);
  });

  testWidgets('a quick second press during the slide change is not lost', (t) async {
    await t.pumpWidget(MaterialApp(
      home: FullscreenSlideOverlay(slides: _slides, initialIndex: 0, accentColor: Colors.blue),
    ));
    await t.pumpAndSettle();
    await t.sendKeyEvent(LogicalKeyboardKey.arrowRight); // cover → slide 2
    await t.pump(const Duration(milliseconds: 40)); // still sliding
    await t.sendKeyEvent(LogicalKeyboardKey.arrowRight); // its first box
    await t.pumpAndSettle();
    expect(find.textContaining('Slide 2 of 3'), findsWidgets);
    expect(_opacityOf(t, 'A list holds'), 1);
  });

  testWidgets('the skill look: a tall ladder on the right, bold stays bold, dark cover',
      (t) async {
    await t.pumpWidget(const MaterialApp(
      home: FullscreenSlideOverlay(
        slides: [
          {'title': 'Cubes', 'body_md': '- Chapter 5'},
          {
            'title': 'Ladder',
            'body_md': '- Divide **by 2** first\n'
                '```\n2 | 3456\n2 | 1728\n2 | 864\n2 | 432\n2 | 216\n2 | 108\n```\n'
                '- Answer: 3456 = 2⁷ × 3³',
          },
          {'title': 'End', 'body_md': '- y'},
        ],
        initialIndex: 1,
        accentColor: Colors.blue,
        label: 'Mathematics · Grade 8 · Cubes',
      ),
    ));
    await t.pumpAndSettle();
    expect(find.text('MATHEMATICS · GRADE 8 · CUBES'), findsOneWidget);
    final point = t.getTopLeft(find.textContaining('Divide'));
    final ladder = t.getTopLeft(find.textContaining('2 | 3456'));
    final answer = t.getTopLeft(find.textContaining('Answer: 3456'));
    expect(ladder.dx, greaterThan(point.dx + 100)); // its own column
    expect(answer.dx, point.dx); // the rest stays on the left
    // **by 2** is a bold run, not plain text or asterisks.
    final rich = t.widget<RichText>(find.byWidgetPredicate(
        (w) => w is RichText && w.text.toPlainText().startsWith('Divide')));
    final bold = <String>[];
    rich.text.visitChildren((span) {
      if (span is TextSpan && span.style?.fontWeight == FontWeight.w800) {
        bold.add(span.text ?? '');
      }
      return true;
    });
    expect(bold, ['by 2']);

    // The cover is the skill's dark ink slide.
    await t.sendKeyEvent(LogicalKeyboardKey.arrowLeft);
    await t.pumpAndSettle();
    final cover = t.widgetList<Container>(find.byType(Container)).where(
        (c) => c.color == const Color(0xFF1B2A41));
    expect(cover, isNotEmpty);
  });

  testWidgets('a markdown table is one aligned box; PowerPoint soft breaks are spaces',
      (t) async {
    await t.pumpWidget(const MaterialApp(
      home: FullscreenSlideOverlay(
        slides: [
          {'title': 'Cover', 'body_md': '- x'},
          {
            'title': 'Cubes\vtable',
            'body_md': '- Learn\vthese\n| n | n³ |\n|---|---|\n| 2 | 8 |\n| 10 | 1000 |',
          },
          {'title': 'End', 'body_md': '- y'},
        ],
        initialIndex: 1,
        accentColor: Colors.blue,
      ),
    ));
    await t.pumpAndSettle();
    expect(find.text('Cubes table'), findsOneWidget);
    expect(find.text('Learn these'), findsOneWidget);
    expect(find.text('n    n³\n2    8\n10   1000'), findsOneWidget);
    expect(find.textContaining('---'), findsNothing);
    // Two boxes, two clicks: the point, then the whole table.
    await t.sendKeyEvent(LogicalKeyboardKey.space);
    await t.sendKeyEvent(LogicalKeyboardKey.space);
    await t.pumpAndSettle();
    expect(_opacityOf(t, '10   1000'), 1);
    expect(find.textContaining('Slide 2 of 3'), findsWidgets);
  });

  testWidgets('a crowded slide continues on "(continued)" pages, numbered as one slide',
      (t) async {
    final points = List.generate(30, (i) => '- point number $i with some words to fill a line');
    await t.pumpWidget(MaterialApp(
      home: FullscreenSlideOverlay(
        slides: [
          {'title': 'Cover', 'body_md': '- x'},
          {'title': 'Many', 'body_md': points.join('\n'), 'speaker_notes': 'say this once'},
          {'title': 'End', 'body_md': '- y'},
        ],
        initialIndex: 1,
        accentColor: Colors.blue,
      ),
    ));
    await t.pumpAndSettle();
    final seen = <String>{};
    final titles = <String>[];
    var notesPages = 0;
    for (var k = 0; k < 60 && find.text('End').evaluate().isEmpty; k++) {
      expect(find.textContaining('Slide 2 of 3'), findsOneWidget);
      final title = find.textContaining('Many').evaluate().isEmpty
          ? null
          : (find.textContaining('Many').evaluate().first.widget as Text).data!;
      if (title != null && (titles.isEmpty || titles.last != title || seen.isEmpty)) {
        if (titles.isEmpty || titles.last != title) titles.add(title);
      }
      for (var i = 0; i < 30; i++) {
        if (find.textContaining('point number $i ', findRichText: true).evaluate().isNotEmpty) {
          seen.add('$i');
        }
      }
      await t.sendKeyEvent(LogicalKeyboardKey.keyN);
      await t.pumpAndSettle();
      if (find.text('say this once').evaluate().isNotEmpty) notesPages++;
      await t.sendKeyEvent(LogicalKeyboardKey.keyN);
      await t.pumpAndSettle();
      await t.sendKeyEvent(LogicalKeyboardKey.space);
      await t.pumpAndSettle();
    }
    expect(seen.length, 30);
    expect(titles.first, 'Many');
    expect(titles.skip(1), everyElement('Many (continued)'));
    expect(titles.length, greaterThan(1));
    expect(find.textContaining('Slide 3 of 3'), findsOneWidget);
    expect(notesPages, greaterThan(0));
  });

  testWidgets('a normal slide is not split', (t) async {
    await t.pumpWidget(MaterialApp(
      home: FullscreenSlideOverlay(slides: _slides, initialIndex: 1, accentColor: Colors.blue),
    ));
    await t.pumpAndSettle();
    for (var k = 0; k < 3; k++) {
      await t.sendKeyEvent(LogicalKeyboardKey.space);
      await t.pumpAndSettle();
    }
    expect(find.textContaining('(continued)'), findsNothing);
    await t.sendKeyEvent(LogicalKeyboardKey.space);
    await t.pumpAndSettle();
    expect(find.textContaining('Slide 3 of 3'), findsOneWidget);
  });
}
