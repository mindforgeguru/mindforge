import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../theme/app_theme.dart';

/// A button for actions that can't be undone: the finger has to stay down
/// for [holdDuration] while a fill sweeps across it. Let go early and the
/// fill drains back and the button says "Keep holding". A habitual tap on a
/// "Delete" no longer deletes.
///
/// Screen readers and keyboards confirm with a normal activation: holding
/// is awkward there, and the dialog's text has already been read out.
class HoldToConfirmButton extends StatefulWidget {
  /// The action, e.g. "Delete" or "Delete all"; shown as "Hold to delete".
  final String label;

  /// Called once, when the hold completes. Null disables the button.
  final VoidCallback? onConfirmed;

  /// Defaults to the app's red.
  final Color? color;

  final Duration holdDuration;

  const HoldToConfirmButton({
    super.key,
    required this.label,
    required this.onConfirmed,
    this.color,
    this.holdDuration = const Duration(milliseconds: 1000),
  });

  /// "Delete all" -> "Hold to delete all".
  static String holdText(String label) => label.isEmpty
      ? 'Hold to confirm'
      : 'Hold to ${label[0].toLowerCase()}${label.substring(1)}';

  @override
  State<HoldToConfirmButton> createState() => _HoldToConfirmButtonState();
}

class _HoldToConfirmButtonState extends State<HoldToConfirmButton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _fill = AnimationController(
    vsync: this,
    duration: widget.holdDuration,
    reverseDuration: const Duration(milliseconds: 250),
  )..addStatusListener(_onStatus);

  bool _done = false;
  bool _nudge = false; // "Keep holding" after letting go early
  bool _focused = false;

  bool get _enabled => widget.onConfirmed != null && !_done;

  void _onStatus(AnimationStatus s) {
    if (s == AnimationStatus.completed && !_done) _confirm();
  }

  void _confirm() {
    if (_done || widget.onConfirmed == null) return;
    _done = true;
    HapticFeedback.heavyImpact();
    widget.onConfirmed!();
  }

  void _start() {
    if (!_enabled) return;
    HapticFeedback.selectionClick();
    setState(() => _nudge = false);
    _fill.forward();
  }

  void _release() {
    if (_done || _fill.isCompleted) return;
    // Started (even if not one frame has drawn yet: a quick tap) -> nudge.
    if (_fill.isAnimating || _fill.value > 0) setState(() => _nudge = true);
    _fill.reverse();
  }

  @override
  void dispose() {
    _fill.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final color = widget.color ?? AppColors.error;
    final text = _nudge ? 'Keep holding…' : HoldToConfirmButton.holdText(widget.label);
    final style = Theme.of(context).textTheme.labelLarge?.copyWith(
          fontWeight: FontWeight.w600,
        ) ??
        const TextStyle(fontWeight: FontWeight.w600);
    final radius = BorderRadius.circular(20);

    Widget label(Color c) => Padding(
          padding: const EdgeInsets.symmetric(horizontal: 18),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.touch_app_outlined, size: 18, color: c),
              const SizedBox(width: 6),
              // Wraps rather than spilling out on a small phone's dialog.
              Flexible(
                child: Text(text,
                    textAlign: TextAlign.center,
                    style: style.copyWith(color: c)),
              ),
            ],
          ),
        );

    return Semantics(
      button: true,
      enabled: widget.onConfirmed != null,
      label: HoldToConfirmButton.holdText(widget.label),
      excludeSemantics: true,
      onTap: widget.onConfirmed == null ? null : _confirm,
      child: FocusableActionDetector(
        enabled: widget.onConfirmed != null,
        mouseCursor: widget.onConfirmed == null
            ? SystemMouseCursors.basic
            : SystemMouseCursors.click,
        onShowFocusHighlight: (f) => setState(() => _focused = f),
        actions: {
          ActivateIntent: CallbackAction<ActivateIntent>(onInvoke: (_) {
            _confirm();
            return null;
          }),
        },
        child: Listener(
          // Raw pointer events: no tap/long-press timing to wait for, and a
          // finger that slides off still counts as letting go.
          onPointerDown: (_) => _start(),
          onPointerUp: (_) => _release(),
          onPointerCancel: (_) => _release(),
          child: Opacity(
            opacity: widget.onConfirmed == null ? 0.45 : 1,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 40),
              child: DecoratedBox(
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.10),
                  borderRadius: radius,
                  border: Border.all(
                      color: _focused ? AppColors.primary : color,
                      width: _focused ? 2 : 1.5),
                ),
                child: ClipRRect(
                  borderRadius: radius,
                  child: AnimatedBuilder(
                    animation: _fill,
                    builder: (context, _) => Stack(
                      alignment: Alignment.center,
                      children: [
                        // Underneath: coloured words on the pale button.
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 10),
                          child: label(color),
                        ),
                        // On top: the fill, with white words, revealed from
                        // the left as the hold goes on.
                        Positioned.fill(
                          child: ClipRect(
                            clipper: _LeftPart(_fill.value),
                            child: ColoredBox(
                              color: color,
                              child: Center(child: label(Colors.white)),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _LeftPart extends CustomClipper<Rect> {
  final double fraction;
  const _LeftPart(this.fraction);
  @override
  Rect getClip(Size size) =>
      Rect.fromLTWH(0, 0, size.width * fraction, size.height);
  @override
  bool shouldReclip(_LeftPart old) => old.fraction != fraction;
}
