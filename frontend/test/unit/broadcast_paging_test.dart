import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/broadcast_paging.dart';
import 'package:mindforge/core/widgets/load_more_button.dart';

/// Teacher and admin broadcast lists come 200 at a time (they used to send
/// the whole history: 16 MB for 15,000 broadcasts).
void main() {
  List<Map<String, dynamic>> rows(int from, int n) =>
      [for (var i = from; i < from + n; i++) {'id': i}];

  test('fetches the asked-for pages in order', () async {
    final calls = <List<int>>[];
    final out = await fetchBroadcastPages((skip, limit) async {
      calls.add([skip, limit]);
      return rows(skip, limit);
    }, 3);
    expect(calls, [
      [0, 200],
      [200, 200],
      [400, 200]
    ]);
    expect(out.length, 600);
  });

  test('stops at a short page', () async {
    var n = 0;
    final out = await fetchBroadcastPages((skip, limit) async {
      n++;
      return skip == 0 ? rows(0, 200) : rows(200, 37);
    }, 5);
    expect(n, 2);
    expect(out.length, 237);
  });

  test('a broadcast sent between pages does not show twice', () async {
    // Page 2 shifted by one: its first row is page 1's last.
    final out = await fetchBroadcastPages(
        (skip, limit) async => skip == 0 ? rows(0, 200) : rows(199, 200), 2);
    final ids = out.map((r) => (r as Map)['id']).toList();
    expect(ids.length, ids.toSet().length);
    expect(ids.length, 399);
  });

  test('Load more shows only while every page came back full', () {
    expect(broadcastsMayHaveMore(200, 1), isTrue);
    expect(broadcastsMayHaveMore(199, 1), isFalse);
    expect(broadcastsMayHaveMore(400, 2), isTrue);
    expect(broadcastsMayHaveMore(237, 2), isFalse);
    expect(broadcastsMayHaveMore(0, 1), isFalse);
  });

  testWidgets('Load more button taps, and shows a spinner while loading',
      (tester) async {
    var taps = 0;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: LoadMoreButton(loading: false, onPressed: () => taps++))));
    await tester.tap(find.text('Load more'));
    expect(taps, 1);
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: LoadMoreButton(loading: true, onPressed: () => taps++))));
    expect(find.text('Load more'), findsNothing);
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
  });
}
