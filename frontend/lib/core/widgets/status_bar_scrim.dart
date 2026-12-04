import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// A navy strip behind the status bar, for screens without an app bar.
///
/// Those screens open on a navy header, so the clock and battery are drawn
/// white. Once the page scrolled, light content slid under them and they could
/// not be read. Nothing is drawn where there is no status bar (web, landscape).
class StatusBarScrim extends StatelessWidget {
  final Widget child;
  const StatusBarScrim({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    final top = MediaQuery.of(context).padding.top;
    if (top == 0) return child;
    return Stack(
      children: [
        child,
        Positioned(
          top: 0,
          left: 0,
          right: 0,
          height: top,
          child: IgnorePointer(child: ColoredBox(color: AppColors.primary)),
        ),
      ],
    );
  }
}
