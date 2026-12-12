/// Teacher and admin broadcast lists load a page at a time, newest first.
/// They used to fetch the school's whole history on every open (16 MB for
/// 15,000 broadcasts in a 2026-12-12 load test).
const int kBroadcastPageSize = 200;

/// The first [pages] pages, in order, stopping at a short page. A broadcast
/// sent between two page fetches shifts the rest down by one, so rows are
/// de-duplicated by id.
Future<List<dynamic>> fetchBroadcastPages(
  Future<List<dynamic>> Function(int skip, int limit) page,
  int pages,
) async {
  final out = <dynamic>[];
  final seen = <Object?>{};
  for (var p = 0; p < pages; p++) {
    final rows = await page(p * kBroadcastPageSize, kBroadcastPageSize);
    for (final r in rows) {
      final id = r is Map ? r['id'] : r;
      if (seen.add(id)) out.add(r);
    }
    if (rows.length < kBroadcastPageSize) break;
  }
  return out;
}

/// Whether "Load more" should show: every page asked for came back full.
bool broadcastsMayHaveMore(int loaded, int pages) =>
    loaded >= pages * kBroadcastPageSize;
