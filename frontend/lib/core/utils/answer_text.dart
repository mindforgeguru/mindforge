// Compares typed answers the way the server does
// (backend/app/core/answer_text.py): lower-cased, apostrophes dropped, any
// other character that isn't a letter, digit or combining mark turned into a
// space, spaces collapsed. "photosynthesis." used to score 0 against
// "Photosynthesis" (2026-12-09). Invisible format characters are dropped, not
// turned into spaces, as on the server (2026-12-13). The server also folds
// Unicode forms (NFKC), which Dart can't; the review screen now shows the
// server's own verdict, so this is only the fallback for older servers.

final _apostrophes = RegExp("['’‘`]");
final _format = RegExp(r'\p{Cf}', unicode: true);
final _other = RegExp(r'[^\p{L}\p{N}\p{M}]', unicode: true);
final _spaces = RegExp(r'\s+');

String normalizeAnswer(String text) => text
    .toLowerCase()
    .replaceAll(_format, '')
    .replaceAll(_apostrophes, '')
    .replaceAll(_other, ' ')
    .trim()
    .replaceAll(_spaces, ' ');
