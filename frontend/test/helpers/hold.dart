import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/widgets/hold_to_confirm_button.dart';

/// Presses and holds a [HoldToConfirmButton] until it confirms, as a person
/// must since 2026-12-21. [label] is the action, e.g. 'Delete'.
Future<void> holdToConfirm(WidgetTester tester, String label) async {
  final button = find.widgetWithText(
      HoldToConfirmButton, HoldToConfirmButton.holdText(label));
  final g = await tester.startGesture(tester.getCenter(button.first));
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 1100));
  await g.up();
}
