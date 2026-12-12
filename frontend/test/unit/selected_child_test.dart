import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/parent/providers/parent_provider.dart';

void main() {
  final kids = [
    {'student_id': 1, 'grade': 9},
    {'student_id': 2, 'grade': 10},
  ];

  test('no choice means the first child', () {
    expect(effectiveChildId(null, kids), isNull);
  });

  test('a linked child stays chosen', () {
    expect(effectiveChildId(2, kids), 2);
  });

  test('a child no longer linked falls back to the first', () {
    expect(effectiveChildId(2, [kids.first]), isNull);
  });

  test('the choice is kept while the list is loading', () {
    expect(effectiveChildId(2, null), 2);
  });

  test('providers: unlinking the chosen child switches back to the first',
      () async {
    var linked = kids;
    final c = ProviderContainer(overrides: [
      parentChildrenProvider.overrideWith((ref) async => linked),
    ]);
    addTearDown(c.dispose);
    await c.read(parentChildrenProvider.future);
    c.read(chosenChildIdProvider.notifier).state = 2;
    expect(c.read(selectedChildIdProvider), 2);

    linked = [kids.first]; // an admin moved child 2 to another parent
    c.invalidate(parentChildrenProvider); // the dashboard's pull-to-refresh
    await c.read(parentChildrenProvider.future);
    expect(c.read(selectedChildIdProvider), isNull);
  });
}
