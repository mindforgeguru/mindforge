import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

/// Web links in [text], for [LinkText]. Only http and https: a teacher's text
/// must never open javascript:, file: or an app's own scheme. Punctuation
/// that ends a sentence ("…at https://x.org/t.") stays out of the link.
final _link = RegExp(r'https?://[^\s<>"]+', caseSensitive: false);
const _trailing = '.,;:!?)]}\'"';

/// The text split into plain runs and links, in order.
@visibleForTesting
List<({String text, Uri? link})> splitLinks(String text) {
  final parts = <({String text, Uri? link})>[];
  var at = 0;
  for (final m in _link.allMatches(text)) {
    var url = m.group(0)!;
    while (url.isNotEmpty && _trailing.contains(url[url.length - 1])) {
      url = url.substring(0, url.length - 1);
    }
    final uri = Uri.tryParse(url);
    if (uri == null || !uri.hasAuthority || uri.host.isEmpty) continue;
    if (m.start > at) parts.add((text: text.substring(at, m.start), link: null));
    parts.add((text: url, link: uri));
    at = m.start + url.length;
  }
  if (at < text.length) parts.add((text: text.substring(at), link: null));
  return parts;
}

/// Selectable text whose web links open in the browser.
///
/// Homework descriptions are typed as "Test Link / Instructions", but showed
/// as plain text that could be neither tapped nor copied, so a student had to
/// retype a long form link by hand (2026-12-17).
class LinkText extends StatefulWidget {
  final String text;
  final TextStyle? style;
  const LinkText(this.text, {super.key, this.style});

  @override
  State<LinkText> createState() => _LinkTextState();
}

class _LinkTextState extends State<LinkText> {
  final _taps = <TapGestureRecognizer>[];

  @override
  void dispose() {
    for (final t in _taps) {
      t.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    for (final t in _taps) {
      t.dispose();
    }
    _taps.clear();
    final linkStyle = TextStyle(
      color: Theme.of(context).colorScheme.primary,
      decoration: TextDecoration.underline,
    );
    return SelectableText.rich(
      TextSpan(
        style: widget.style,
        children: [
          for (final p in splitLinks(widget.text))
            if (p.link == null)
              TextSpan(text: p.text)
            else
              TextSpan(
                text: p.text,
                style: linkStyle,
                recognizer: (TapGestureRecognizer()
                  ..onTap = () => launchUrl(p.link!,
                      mode: LaunchMode.externalApplication))
                  .also(_taps.add),
              ),
        ],
      ),
    );
  }
}

extension<T> on T {
  T also(void Function(T) f) {
    f(this);
    return this;
  }
}
