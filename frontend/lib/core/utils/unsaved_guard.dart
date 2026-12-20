import 'package:flutter/material.dart';

/// Lets a screen with unsaved edits stop the app's own navigation bars.
///
/// `PopScope` covers Back and the iOS edge swipe, but the bottom bar and the
/// side nav switch tabs with `context.go`, which replaces the route without
/// popping it, so a teacher's 64 unsaved homework marks vanished on a tab tap.
/// A screen registers a check while it is open; the nav widgets ask it first.
typedef LeaveCheck = Future<bool> Function();

/// Innermost last. A pop-up form registers its own check over its screen's; with
/// room for only one, closing the pop-up left the screen unguarded (2026-12-20).
final List<LeaveCheck> _checks = [];

/// Register [check]. Only the screen that set it should clear it, so pass the
/// same function to [clearUnsavedCheck].
void setUnsavedCheck(LeaveCheck check) => _checks.add(check);

// Two reads of one method are equal, not identical; `remove` compares with ==.
void clearUnsavedCheck(LeaveCheck check) => _checks.remove(check);

/// True when navigation may go ahead (nothing unsaved, or the user agreed).
Future<bool> mayLeave() async {
  for (final check in _checks.reversed.toList()) {
    if (!await check()) return false;
  }
  return true;
}

/// Guard for a screen (or sheet) that edits locally until the user saves.
///
/// Wrap the screen's root in [guardUnsaved]: Back, the iOS edge swipe, a tap
/// outside a sheet and the app's nav bars all ask before discarding.
mixin UnsavedChangesGuard<T extends StatefulWidget> on State<T> {
  /// True while there are edits the server doesn't have.
  bool get hasUnsavedChanges;

  /// The dialog's body, e.g. "The marks you entered haven't been saved yet."
  String get unsavedMessage;

  @override
  void initState() {
    super.initState();
    setUnsavedCheck(_mayLeave);
  }

  @override
  void dispose() {
    clearUnsavedCheck(_mayLeave);
    super.dispose();
  }

  Future<bool> _mayLeave() async =>
      !hasUnsavedChanges || await confirmDiscard();

  /// Ask whether to throw the edits away. True = discard.
  Future<bool> confirmDiscard() async {
    if (!mounted) return true;
    final leave = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Discard changes?'),
        content: Text(unsavedMessage),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Keep editing'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            style: TextButton.styleFrom(foregroundColor: Colors.red.shade700),
            child: const Text('Discard'),
          ),
        ],
      ),
    );
    return leave == true;
  }

  Widget guardUnsaved(Widget child) => PopScope(
        canPop: !hasUnsavedChanges,
        onPopInvokedWithResult: (didPop, _) async {
          if (didPop) return;
          if (await confirmDiscard() && mounted) {
            clearUnsavedCheck(_mayLeave);
            Navigator.of(context).pop();
          }
        },
        child: child,
      );

  /// [guardUnsaved] for a pop-up form. A tap outside it threw the typing away
  /// (QA 2026-12-19). Its own buttons close it with `Navigator.pop`, which
  /// doesn't ask. Nothing closes it while [saving]. The check runs when the tap
  /// comes, so the form needn't rebuild on each keystroke.
  Widget guardUnsavedPopup({required bool saving, required Widget child}) =>
      PopScope(
        canPop: false,
        onPopInvokedWithResult: (didPop, _) async {
          if (didPop || saving) return;
          if (!hasUnsavedChanges || await confirmDiscard()) {
            if (mounted) Navigator.of(context).pop();
          }
        },
        child: child,
      );
}

/// Holds a form still while it saves. A change made after the save was sent
/// isn't in it, but the form then counts as saved: a student marked absent
/// during a slow "Submitting…" went back to Present under "Attendance
/// submitted successfully!" (2026-12-19).
class FrozenWhileSaving extends StatelessWidget {
  final bool saving;
  final Widget child;
  const FrozenWhileSaving({super.key, required this.saving, required this.child});

  @override
  Widget build(BuildContext context) => ExcludeFocus(
        excluding: saving,
        child: AbsorbPointer(absorbing: saving, child: child),
      );
}
