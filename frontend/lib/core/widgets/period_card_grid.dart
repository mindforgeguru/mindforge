import 'package:flutter/material.dart';

/// Lays out today's period cards on Home.
///
/// They used to share a single row however many there were: six periods were
/// ~54 px each on a phone (times cut to "09:0…", subjects split mid-word) and
/// with eight the last one ran off the screen. Cards now keep a readable width
/// and wrap into even rows, so every period is still visible without scrolling.
class PeriodCardGrid extends StatelessWidget {
  final int count;
  final Widget Function(int index, double width, double height) cardBuilder;

  const PeriodCardGrid({
    super.key,
    required this.count,
    required this.cardBuilder,
  });

  /// Room for the period badge beside "09:00 – 09:45".
  static const double _minCardWidth = 104;

  /// A lone card shouldn't stretch right across the row.
  static const double _maxSingleRowWidth = 160;

  @override
  Widget build(BuildContext context) {
    if (count == 0) return const SizedBox.shrink();
    return LayoutBuilder(builder: (context, constraints) {
      final w = constraints.maxWidth;
      final hPad = (w * 0.04).clamp(12.0, 18.0);
      final gap = (w * 0.018).clamp(5.0, 8.0);
      final inner = w - hPad * 2;

      final fit = ((inner + gap) / (_minCardWidth + gap)).floor().clamp(1, count);
      final rows = (count / fit).ceil();
      // Even rows: six cards where five fit read better as 3 + 3 than 5 + 1.
      final columns = (count / rows).ceil();
      // Rounded down, so the last card of a row never wraps on a rounding error.
      var cardW = ((inner - gap * (columns - 1)) / columns).floorToDouble();
      if (rows == 1 && cardW > _maxSingleRowWidth) cardW = _maxSingleRowWidth;
      final cardH = (w * 0.28).clamp(95.0, 122.0);

      return Padding(
        padding: EdgeInsets.fromLTRB(hPad, 0, hPad, 12),
        child: Wrap(
          spacing: gap,
          runSpacing: gap,
          children: [
            for (int i = 0; i < count; i++) cardBuilder(i, cardW, cardH),
          ],
        ),
      );
    });
  }
}
