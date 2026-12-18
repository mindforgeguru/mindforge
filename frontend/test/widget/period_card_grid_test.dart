import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/period_card_grid.dart';

// Today's periods shared one row on Home: ~54 px each on a phone with six, and
// with eight the last ran off the screen (QA 2026-12-18).
void main() {
  for (final width in [320.0, 360.0, 390.0, 600.0, 1024.0]) {
    for (final count in [1, 2, 5, 6, 8, 12]) {
      testWidgets('$count periods at $width px are readable and on screen',
          (tester) async {
        tester.view.devicePixelRatio = 1;
        tester.view.physicalSize = Size(width, 1600);
        addTearDown(tester.view.reset);
        await tester.pumpWidget(MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: PeriodCardGrid(
                count: count,
                cardBuilder: (i, w, h) => SizedBox(
                    key: ValueKey('p$i'), width: w, height: h),
              ),
            ),
          ),
        ));
        expect(tester.takeException(), isNull);
        final perRow = <double, int>{};
        for (var i = 0; i < count; i++) {
          final r = tester.getRect(find.byKey(ValueKey('p$i')));
          expect(r.width, greaterThanOrEqualTo(100));
          expect(r.left, greaterThanOrEqualTo(0));
          expect(r.right, lessThanOrEqualTo(width));
          perRow[r.top] = (perRow[r.top] ?? 0) + 1;
        }
        // Even rows: six never shows as five and a straggler.
        if (count == 6) expect(perRow.values.toSet().length, 1);
      });
    }
  }
}
