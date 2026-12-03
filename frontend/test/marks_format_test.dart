import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/utils/marks.dart';

void main() {
  test('marks read as written', () {
    expect(fmtMarks(7), '7');
    expect(fmtMarks(7.0), '7');
    expect(fmtMarks(7.5), '7.5');
    expect(fmtMarks(7.25), '7.25');
    expect(fmtMarks(10), '10');
    expect(fmtMarks(100.0), '100');
    expect(fmtMarks(0), '0');
  });
}
