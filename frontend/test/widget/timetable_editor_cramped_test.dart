// The timetable editor puts its grade picker and week strip away while the
// keyboard is up on a small phone (2026-12-10): pinned above, they left an
// iPhone SE about 45 pt for the period being edited.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/teacher/screens/timetable_screen.dart';

Future<(bool, double)> _probe(WidgetTester tester,
    {required double keyboard, double height = 667}) async {
  tester.view.physicalSize = Size(375, height);
  tester.view.devicePixelRatio = 1;
  tester.view.viewInsets = FakeViewPadding(bottom: keyboard);
  addTearDown(tester.view.reset);
  late bool cramped;
  late double bodyInset;
  await tester.pumpWidget(MaterialApp(
    home: Scaffold(
      appBar: AppBar(toolbarHeight: 150),
      body: LayoutBuilder(builder: (context, box) {
        cramped = timetableEditorCramped(context, box.maxHeight);
        bodyInset = MediaQuery.viewInsetsOf(context).bottom;
        return const SizedBox.expand();
      }),
    ),
  ));
  return (cramped, bodyInset);
}

void main() {
  testWidgets('keyboard up on an iPhone SE: put the pickers away',
      (tester) async {
    final (cramped, bodyInset) = await _probe(tester, keyboard: 260);
    expect(cramped, isTrue);
    // Why it asks the view: the Scaffold hides the keyboard from its body.
    expect(bodyInset, 0);
  });

  testWidgets('no keyboard: pickers stay, even when short (landscape)',
      (tester) async {
    expect((await _probe(tester, keyboard: 0)).$1, isFalse);
    expect((await _probe(tester, keyboard: 0, height: 375)).$1, isFalse);
  });

  testWidgets('keyboard up on a tall tablet: pickers stay', (tester) async {
    expect((await _probe(tester, keyboard: 300, height: 1366)).$1, isFalse);
  });
}
