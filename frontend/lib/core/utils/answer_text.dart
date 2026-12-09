// Compares typed answers the way the server does
// (backend/app/core/answer_text.py): lower-cased, apostrophes dropped, any
// other character that isn't a letter, digit or combining mark turned into a
// space, spaces collapsed. "photosynthesis." used to score 0 against
// "Photosynthesis" (2026-12-09).

final _apostrophes = RegExp("['’‘`]");
final _other = RegExp(r'[^\p{L}\p{N}\p{M}]', unicode: true);
final _spaces = RegExp(r'\s+');

String normalizeAnswer(String text) => text
    .toLowerCase()
    .replaceAll(_apostrophes, '')
    .replaceAll(_other, ' ')
    .trim()
    .replaceAll(_spaces, ' ');
