// The Knowledge Base tabs fit or scroll (2026-12-10): on an iPhone SE the
// fourth label was cut to "Presentatio".
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/teacher/screens/database_screen.dart';

Future<void> _pump(WidgetTester tester, double width) async {
  tester.view.physicalSize = Size(width, 800);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(
    home: DefaultTabController(
      length: 4,
      child: Builder(
        builder: (context) => Scaffold(
          appBar: AppBar(
              bottom: knowledgeTabBar(
                  context, DefaultTabController.of(context))),
        ),
      ),
    ),
  ));
}

void _expectWhole(WidgetTester tester, String label) {
  final p = tester.renderObject<RenderParagraph>(find.text(label));
  expect(p.size.width,
      greaterThanOrEqualTo(p.getMaxIntrinsicWidth(double.infinity) - 0.5),
      reason: '"$label" is cut off');
}

void main() {
  for (final width in [375.0, 1024.0]) {
    testWidgets('every label is whole at $width px', (tester) async {
      await _pump(tester, width);
      for (final l in ['Old Tests', 'Chapters', 'Syllabus', 'Presentations']) {
        _expectWhole(tester, l);
      }
    });
  }
}
