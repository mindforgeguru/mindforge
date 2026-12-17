import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/api/api_client.dart';

void main() {
  test('reads the server file name from Content-Disposition', () {
    expect(
        fileNameFromDisposition(
            'attachment; filename="grade-8_cubes-and-cube-roots_presentation.pptx"'),
        'grade-8_cubes-and-cube-roots_presentation.pptx');
    expect(
        fileNameFromDisposition(
            "attachment; filename=\"a_b.pptx\"; filename*=UTF-8''%E0%A4%85_b.pptx"),
        'अ_b.pptx');
    expect(fileNameFromDisposition(null), isNull);
    expect(fileNameFromDisposition('inline'), isNull);
  });
}
