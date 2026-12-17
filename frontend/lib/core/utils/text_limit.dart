import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Text limits as the server counts them.
///
/// The server's limits mirror database columns, and Postgres counts code
/// points; Flutter's `maxLength` counts letters as the eye sees them. A Hindi
/// letter like "क्षि" is one letter but four code points, so a Hindi title the
/// counter called 150/300 was refused when saved (2026-12-17). For English the
/// two counts are the same.
class CodePointLimit extends TextInputFormatter {
  final int max;
  const CodePointLimit(this.max);

  @override
  TextEditingValue formatEditUpdate(TextEditingValue oldValue, TextEditingValue newValue) =>
      newValue.text.runes.length <= max ? newValue : oldValue;
}

/// The field's counter in the server's count. `text` returns the current
/// text (a controller's, or the variable `onChanged` keeps).
InputCounterWidgetBuilder codePointCounter(String Function() text, int max) =>
    (context, {required currentLength, required isFocused, maxLength}) {
      final n = text().runes.length;
      return Semantics(
        liveRegion: isFocused,
        child: Text('$n/$max',
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                color: n >= max ? Theme.of(context).colorScheme.error : null)),
      );
    };
