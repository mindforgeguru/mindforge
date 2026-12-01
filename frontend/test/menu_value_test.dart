import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/menu_value.dart';

void main() {
  test('keeps a value that is still an item', () {
    expect(presentOrNull(16715, [16715, 16717]), 16715);
  });

  test('a value that dropped out of the list becomes null', () {
    expect(presentOrNull(16717, [16715]), isNull);
    expect(presentOrNull(8, const <int>[]), isNull);
  });

  test('null stays null', () {
    expect(presentOrNull<int>(null, [1, 2]), isNull);
  });
}
