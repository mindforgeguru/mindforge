// Hold to Confirm (2026-12-21): a habitual tap on "Delete" no longer deletes;
// the finger must stay down while the fill sweeps across.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/hold_to_confirm_button.dart';

Future<List<int>> _pump(WidgetTester t, {bool enabled = true}) async {
  final calls = <int>[];
  await t.pumpWidget(MaterialApp(
    home: Scaffold(
      body: Center(
        child: HoldToConfirmButton(
          label: 'Delete all',
          onConfirmed: enabled ? () => calls.add(1) : null,
        ),
      ),
    ),
  ));
  return calls;
}

void main() {
  test('wording', () {
    expect(HoldToConfirmButton.holdText('Delete all'), 'Hold to delete all');
    expect(HoldToConfirmButton.holdText('Revoke'), 'Hold to revoke');
  });

  testWidgets('a quick tap does nothing and says to keep holding', (t) async {
    final calls = await _pump(t);
    expect(find.text('Hold to delete all'), findsWidgets);
    await t.tap(find.byType(HoldToConfirmButton));
    await t.pump(const Duration(milliseconds: 50));
    expect(find.text('Keep holding…'), findsWidgets);
    await t.pumpAndSettle();
    expect(calls, isEmpty);
  });

  testWidgets('letting go halfway does nothing; the fill drains back',
      (t) async {
    final calls = await _pump(t);
    final g = await t.startGesture(t.getCenter(find.byType(HoldToConfirmButton)));
    await t.pump();
    await t.pump(const Duration(milliseconds: 500));
    await g.up();
    await t.pumpAndSettle();
    expect(calls, isEmpty);
  });

  testWidgets('holding for a second confirms, exactly once', (t) async {
    final calls = await _pump(t);
    final g = await t.startGesture(t.getCenter(find.byType(HoldToConfirmButton)));
    await t.pump();
    await t.pump(const Duration(milliseconds: 1100));
    expect(calls, [1]);
    await t.pump(const Duration(milliseconds: 500));
    await g.up();
    await t.pumpAndSettle();
    // A second hold on the same button does not confirm twice.
    final g2 = await t.startGesture(t.getCenter(find.byType(HoldToConfirmButton)));
    await t.pump();
    await t.pump(const Duration(milliseconds: 1100));
    await g2.up();
    expect(calls, [1]);
  });

  testWidgets('disabled: holding does nothing', (t) async {
    final calls = await _pump(t, enabled: false);
    final g = await t.startGesture(t.getCenter(find.byType(HoldToConfirmButton)));
    await t.pump();
    await t.pump(const Duration(milliseconds: 1200));
    await g.up();
    expect(calls, isEmpty);
  });

  testWidgets('a screen reader confirms by activating it', (t) async {
    final handle = t.ensureSemantics();
    final calls = await _pump(t);
    expect(find.bySemanticsLabel('Hold to delete all'), findsOneWidget);
    t.semantics.tap(find.semantics.byLabel('Hold to delete all'));
    await t.pump();
    expect(calls, [1]);
    handle.dispose();
  });
}
