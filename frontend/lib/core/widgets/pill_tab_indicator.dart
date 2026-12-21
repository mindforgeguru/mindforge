import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// "Tab Pill Glide": a soft pill behind the chosen tab, edged in the
/// school's accent colour. Set app-wide in the theme with
/// [TabIndicatorAnimation.elastic], so it stretches as it glides between
/// tabs. Drawn over the dark header, where every tab bar sits: the white
/// tab words stay readable whatever a school's colours are.
class PillTabIndicator extends Decoration {
  const PillTabIndicator();

  /// Room left above/below and beside the pill inside each tab.
  static const EdgeInsets inset = EdgeInsets.symmetric(horizontal: 6, vertical: 7);

  @override
  BoxPainter createBoxPainter([VoidCallback? onChanged]) => _PillPainter();
}

class _PillPainter extends BoxPainter {
  @override
  void paint(Canvas canvas, Offset offset, ImageConfiguration configuration) {
    final size = configuration.size;
    if (size == null || size.isEmpty) return;
    final rect = PillTabIndicator.inset.deflateRect(offset & size);
    if (rect.width <= 0 || rect.height <= 0) return;
    final pill = RRect.fromRectAndRadius(rect, Radius.circular(rect.height / 2));
    canvas.drawRRect(
        pill, Paint()..color = Colors.white.withValues(alpha: 0.16));
    canvas.drawRRect(
        pill,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.5
          // Read at paint time: a school's palette can change while running.
          ..color = AppColors.accent);
  }
}
