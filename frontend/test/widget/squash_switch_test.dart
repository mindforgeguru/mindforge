// The "Toggle Squash" switch (2026-12-21): the knob stretches while it
// slides and springs back round when it lands.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/squash_switch.dart';

class _Host extends StatefulWidget {
  final bool enabled;
  final bool tile;
  const _Host({this.enabled = true, this.tile = false});
  @override
  State<_Host> createState() => _HostState();
}

class _HostState extends State<_Host> {
  bool on = false;
  int calls = 0;
  void _set(bool v) => setState(() {
        calls++;
        on = v;
      });
  @override
  Widget build(BuildContext context) => Center(
        child: widget.tile
            ? SquashSwitchListTile(
                value: on,
                title: const Text('Sunday Classes'),
                onChanged: widget.enabled ? _set : null)
            : SquashSwitch(value: on, onChanged: widget.enabled ? _set : null),
      );
}

Future<_HostState> _pump(WidgetTester t,
    {bool enabled = true, bool tile = false, bool reduceMotion = false}) async {
  await t.pumpWidget(MaterialApp(
    home: MediaQuery(
      data: MediaQueryData(disableAnimations: reduceMotion),
      child: Scaffold(body: _Host(enabled: enabled, tile: tile)),
    ),
  ));
  return t.state<_HostState>(find.byType(_Host));
}

Size _knob(WidgetTester t) => t.getSize(find.byKey(const ValueKey('squash-knob')));
double _knobX(WidgetTester t) =>
    t.getTopLeft(find.byKey(const ValueKey('squash-knob'))).dx;

void main() {
  testWidgets('a tap turns it on, and the knob stretches on the way, then lands round',
      (t) async {
    final host = await _pump(t);
    final startX = _knobX(t);
    await t.tap(find.byType(SquashSwitch));
    expect(host.on, isTrue);
    await t.pump();
    await t.pump(const Duration(milliseconds: 200));
    expect(_knob(t).width, greaterThan(SquashSwitch.knob + 4),
        reason: 'stretched mid-slide');
    expect(_knob(t).height, lessThan(SquashSwitch.knob), reason: 'and squashed');
    await t.pumpAndSettle();
    expect(_knob(t), const Size(SquashSwitch.knob, SquashSwitch.knob));
    expect(_knobX(t), greaterThan(startX + 15), reason: 'landed on the right');

    await t.tap(find.byType(SquashSwitch));
    await t.pumpAndSettle();
    expect(host.on, isFalse);
    expect(_knobX(t), startX);
  });

  testWidgets('held down, the knob widens', (t) async {
    await _pump(t);
    final g = await t.startGesture(t.getCenter(find.byType(SquashSwitch)));
    // A press shows once the tap is sure (after 100 ms), then grows.
    await t.pump(const Duration(milliseconds: 150));
    await t.pump(const Duration(milliseconds: 100));
    expect(_knob(t).width, greaterThan(SquashSwitch.knob + 3));
    await g.cancel();
    await t.pumpAndSettle();
    expect(_knob(t).width, SquashSwitch.knob);
  });

  testWidgets('disabled: no change, and screen readers hear it is disabled',
      (t) async {
    final host = await _pump(t, enabled: false);
    await t.tap(find.byType(SquashSwitch));
    await t.pumpAndSettle();
    expect(host.calls, 0);
    expect(t.getSemantics(find.byType(SquashSwitch)),
        isSemantics(hasToggledState: true, hasEnabledState: true, isEnabled: false));
  });

  testWidgets('screen readers hear on and off', (t) async {
    final host = await _pump(t);
    expect(t.getSemantics(find.byType(SquashSwitch)),
        isSemantics(hasToggledState: true, isToggled: false));
    await t.tap(find.byType(SquashSwitch));
    await t.pumpAndSettle();
    expect(host.on, isTrue);
    expect(t.getSemantics(find.byType(SquashSwitch)),
        isSemantics(hasToggledState: true, isToggled: true, isEnabled: true));
  });

  testWidgets('with reduced motion it jumps, with no squash', (t) async {
    final host = await _pump(t, reduceMotion: true);
    await t.tap(find.byType(SquashSwitch));
    await t.pump();
    expect(host.on, isTrue);
    expect(_knob(t).width, SquashSwitch.knob);
  });

  testWidgets('dragged past halfway it turns on; a short drag springs back',
      (t) async {
    final host = await _pump(t);
    // Past the 18 px a finger must move before it counts as a drag.
    await t.drag(find.byType(SquashSwitch), const Offset(22, 0));
    await t.pumpAndSettle();
    expect(host.on, isFalse);
    await t.drag(find.byType(SquashSwitch), const Offset(60, 0));
    await t.pumpAndSettle();
    expect(host.on, isTrue);
    expect(host.calls, 1);
  });

  testWidgets('the list row flips it from anywhere, once per tap', (t) async {
    final host = await _pump(t, tile: true);
    await t.tap(find.text('Sunday Classes'));
    await t.pumpAndSettle();
    expect(host.on, isTrue);
    await t.tap(find.byType(SquashSwitch));
    await t.pumpAndSettle();
    expect(host.on, isFalse);
    expect(host.calls, 2);
  });
}
