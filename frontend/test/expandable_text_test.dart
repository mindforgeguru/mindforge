import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:mindforge/core/widgets/expandable_text.dart';

Widget _host(String text) => MaterialApp(
      home: Scaffold(
        body: Center(
          child: SizedBox(
            width: 220,
            child: ExpandableText(text,
                style: const TextStyle(fontSize: 12, height: 1.4)),
          ),
        ),
      ),
    );

void main() {
  // Phone faculty cards cut a 500-character bio at three lines for good.
  testWidgets('a short bio has no Read more', (tester) async {
    await tester.pumpWidget(_host('Maths teacher.'));
    expect(find.text('Read more'), findsNothing);
  });

  testWidgets('a long bio opens and closes', (tester) async {
    final bio = List.filled(60, 'physics').join(' ');
    await tester.pumpWidget(_host(bio));
    final text = find.text(bio);
    expect(tester.widget<Text>(text).maxLines, 3);

    await tester.tap(find.text('Read more'));
    await tester.pump();
    expect(tester.widget<Text>(text).maxLines, isNull);
    expect(find.text('Show less'), findsOneWidget);

    await tester.tap(find.text('Show less'));
    await tester.pump();
    expect(tester.widget<Text>(text).maxLines, 3);
  });
}
