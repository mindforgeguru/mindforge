// The app's text limits count code points, as the server and Postgres do: a
// Hindi letter like "क्षि" is four (2026-12-17).
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/text_limit.dart';

void main() {
  testWidgets('a controller field counts and stops at code points', (t) async {
    final ctrl = TextEditingController();
    await t.pumpWidget(MaterialApp(
      home: Scaffold(
        body: TextField(
          controller: ctrl,
          maxLength: 12,
          inputFormatters: const [CodePointLimit(12)],
          buildCounter: codePointCounter(() => ctrl.text, 12),
        ),
      ),
    ));
    await t.enterText(find.byType(TextField), 'क्षि');
    await t.pump();
    expect(find.text('4/12'), findsOneWidget);
    await t.enterText(find.byType(TextField), 'क्षिक्षिक्षि');
    await t.pump();
    expect(find.text('12/12'), findsOneWidget);
    // A 13th code point is refused; the text stays as it was.
    await t.enterText(find.byType(TextField), 'क्षिक्षिक्षिक');
    await t.pump();
    expect(ctrl.text, 'क्षिक्षिक्षि');
    expect(find.text('12/12'), findsOneWidget);
  });

  testWidgets('an onChanged field (no controller) keeps its counter current', (t) async {
    var value = '';
    await t.pumpWidget(MaterialApp(
      home: Scaffold(
        body: TextFormField(
          maxLength: 300,
          inputFormatters: const [CodePointLimit(300)],
          buildCounter: codePointCounter(() => value, 300),
          onChanged: (v) => value = v,
        ),
      ),
    ));
    await t.enterText(find.byType(TextFormField), 'घन');
    await t.pump();
    expect(find.text('2/300'), findsOneWidget);
    await t.enterText(find.byType(TextFormField), 'Cubes');
    await t.pump();
    expect(find.text('5/300'), findsOneWidget);
  });
}
