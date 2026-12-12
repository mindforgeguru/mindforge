import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/services/pending_route.dart';

void main() {
  test('signed in: the notification screen opens at once', () {
    final p = PendingRoute();
    expect(p.offer('/parent/fees', signedIn: true), '/parent/fees');
    expect(p.onAuthChanged(signedIn: true), isNull);
  });

  test('cold start: waits for the saved sign-in, then opens once', () {
    final p = PendingRoute();
    expect(p.offer('/parent/fees', signedIn: false), isNull);
    expect(p.onAuthChanged(signedIn: false), isNull);
    expect(p.onAuthChanged(signedIn: true), '/parent/fees');
    expect(p.onAuthChanged(signedIn: true), isNull);
  });

  test('a later tap replaces an older waiting one', () {
    final p = PendingRoute();
    p.offer('/parent/fees', signedIn: false);
    p.offer('/parent/attendance', signedIn: false);
    expect(p.onAuthChanged(signedIn: true), '/parent/attendance');
  });
}
