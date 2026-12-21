import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../theme/app_theme.dart';

/// An on/off switch whose knob squashes like jelly: it widens when pressed,
/// stretches as it slides (leaning the way it travels) and springs back
/// round when it lands. Same job as [Switch]: [onChanged] null disables it.
///
/// Reads as a switch to screen readers, toggles with Space/Enter when
/// focused, can be dragged, and skips the motion when the device asks for
/// reduced motion.
class SquashSwitch extends StatefulWidget {
  final bool value;
  final ValueChanged<bool>? onChanged;

  /// Track colour when on. Defaults to the app's green.
  final Color? activeColor;

  /// Track colour when off. Defaults to a light grey.
  final Color? inactiveTrackColor;

  const SquashSwitch({
    super.key,
    required this.value,
    required this.onChanged,
    this.activeColor,
    this.inactiveTrackColor,
  });

  static const double trackWidth = 52;
  static const double trackHeight = 32;
  static const double knob = 24;
  static const double _pad = (trackHeight - knob) / 2;
  static const double _travel = trackWidth - knob - 2 * _pad;

  @override
  State<SquashSwitch> createState() => _SquashSwitchState();
}

class _SquashSwitchState extends State<SquashSwitch>
    with TickerProviderStateMixin {
  // Progress of the current slide, 0..1, from [_from] to [_to]. The knob's
  // place follows a springy curve; its stretch follows the plain progress,
  // so it stays stretched for the whole slide, not just the first instant.
  late final AnimationController _slide = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 460),
    value: 1,
  );
  late double _from = widget.value ? 1 : 0;
  late double _to = _from;
  // Set while a finger drags the knob: its place, 0 = off, 1 = on.
  double? _dragPos;
  // 0 = at rest, 1 = held down (knob widened).
  late final AnimationController _press = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 120),
    reverseDuration: const Duration(milliseconds: 260),
  );
  bool _focused = false;

  bool get _dragging => _dragPos != null;

  double get _position {
    if (_dragPos != null) return _dragPos!;
    return _from + (_to - _from) * Curves.easeOutBack.transform(_slide.value);
  }

  bool get _enabled => widget.onChanged != null;

  bool get _reduceMotion => MediaQuery.maybeDisableAnimationsOf(context) ?? false;

  @override
  void didUpdateWidget(SquashSwitch old) {
    super.didUpdateWidget(old);
    if (old.value != widget.value && !_dragging) _animateTo(widget.value);
  }

  void _animateTo(bool on) {
    _from = _position;
    _to = on ? 1 : 0;
    if (_reduceMotion) {
      _from = _to;
      _slide.value = 1;
      return;
    }
    _slide.forward(from: 0);
  }

  void _toggle() {
    if (!_enabled) return;
    HapticFeedback.selectionClick();
    widget.onChanged!(!widget.value);
  }

  void _down() {
    if (_enabled && !_reduceMotion) _press.forward();
  }

  void _up() => _press.reverse();

  void _dragStart(DragStartDetails _) {
    if (!_enabled) return;
    _slide.stop();
    _dragPos = _position.clamp(0.0, 1.0);
    _down();
  }

  void _dragUpdate(DragUpdateDetails d) {
    if (!_dragging) return;
    final dir = Directionality.of(context) == TextDirection.rtl ? -1 : 1;
    setState(() => _dragPos =
        (_dragPos! + dir * d.primaryDelta! / SquashSwitch._travel).clamp(0.0, 1.0));
  }

  void _dragEnd(DragEndDetails _) {
    if (!_dragging) return;
    final on = _dragPos! >= 0.5;
    _animateTo(on); // starts from where the finger left it
    _dragPos = null;
    _up();
    if (on != widget.value) {
      HapticFeedback.selectionClick();
      widget.onChanged!(on);
    }
  }

  @override
  void dispose() {
    _slide.dispose();
    _press.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final on = widget.activeColor ?? AppColors.success;
    final off = widget.inactiveTrackColor ?? const Color(0xFFD5DAE1);
    final rtl = Directionality.of(context) == TextDirection.rtl;

    return Semantics(
      toggled: widget.value,
      enabled: _enabled,
      child: FocusableActionDetector(
        enabled: _enabled,
        mouseCursor:
            _enabled ? SystemMouseCursors.click : SystemMouseCursors.basic,
        onShowFocusHighlight: (f) => setState(() => _focused = f),
        actions: {
          ActivateIntent: CallbackAction<ActivateIntent>(
              onInvoke: (_) {
            _toggle();
            return null;
          }),
        },
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          excludeFromSemantics: true,
          onTapDown: (_) => _down(),
          onTapUp: (_) => _up(),
          onTapCancel: _up,
          onTap: _toggle,
          onHorizontalDragStart: _dragStart,
          onHorizontalDragUpdate: _dragUpdate,
          onHorizontalDragEnd: _dragEnd,
          onHorizontalDragCancel: () {
            if (_dragging) _dragEnd(DragEndDetails());
          },
          // 48 px tall tap target around a 32 px track.
          child: SizedBox(
            width: SquashSwitch.trackWidth + 8,
            height: 48,
            child: Center(
              child: Opacity(
                opacity: _enabled ? 1 : 0.45,
                child: AnimatedBuilder(
                  animation: Listenable.merge([_slide, _press]),
                  builder: (context, _) {
                    final t = _position;
                    final track =
                        Color.lerp(off, on, t.clamp(0.0, 1.0))!;
                    // Stretch while sliding (most at mid-slide), widen
                    // while held.
                    final stretch = _dragging || _from == _to
                        ? 0.0
                        : math.sin(math.pi * _slide.value) * 10;
                    final held = _press.value * 6;
                    final w = SquashSwitch.knob + stretch + held;
                    // Squash: a stretched knob gets a little flatter.
                    final h = SquashSwitch.knob - (stretch + held) * 0.18;
                    // Keep the knob inside the track; when held at an
                    // end it grows towards the middle.
                    final maxLeft =
                        SquashSwitch.trackWidth - SquashSwitch._pad - w;
                    var left = SquashSwitch._pad +
                        t * SquashSwitch._travel -
                        (w - SquashSwitch.knob) * t;
                    left = left.clamp(SquashSwitch._pad, maxLeft);
                    if (rtl) {
                      left = SquashSwitch.trackWidth - left - w;
                    }
                    return Container(
                      width: SquashSwitch.trackWidth,
                      height: SquashSwitch.trackHeight,
                      decoration: BoxDecoration(
                        color: track,
                        borderRadius: BorderRadius.circular(
                            SquashSwitch.trackHeight / 2),
                        border: _focused
                            ? Border.all(color: AppColors.primary, width: 2)
                            : null,
                      ),
                      child: Stack(
                        children: [
                          Positioned(
                            left: left,
                            top: (SquashSwitch.trackHeight - h) / 2,
                            child: Container(
                              key: const ValueKey('squash-knob'),
                              width: w,
                              height: h,
                              decoration: BoxDecoration(
                                color: Colors.white,
                                borderRadius: BorderRadius.circular(h / 2),
                                boxShadow: const [
                                  BoxShadow(
                                    color: Color(0x33000000),
                                    blurRadius: 4,
                                    offset: Offset(0, 1),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// A list row with a [SquashSwitch] at the end; tapping anywhere on the
/// row flips it, like [SwitchListTile].
class SquashSwitchListTile extends StatelessWidget {
  final bool value;
  final ValueChanged<bool>? onChanged;
  final Widget title;
  final Widget? subtitle;
  final EdgeInsetsGeometry? contentPadding;
  final Color? activeColor;

  const SquashSwitchListTile({
    super.key,
    required this.value,
    required this.onChanged,
    required this.title,
    this.subtitle,
    this.contentPadding,
    this.activeColor,
  });

  @override
  Widget build(BuildContext context) {
    return MergeSemantics(
      child: ListTile(
        title: title,
        subtitle: subtitle,
        contentPadding: contentPadding,
        enabled: onChanged != null,
        onTap: onChanged == null ? null : () => onChanged!(!value),
        trailing: SquashSwitch(
          value: value,
          onChanged: onChanged,
          activeColor: activeColor,
        ),
      ),
    );
  }
}
