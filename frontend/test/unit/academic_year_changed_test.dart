import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/admin/providers/admin_provider.dart';

void main() {
  // Users and Teachers went on listing last year's people after Close Year.
  test("closing the year reloads last year's lists", () async {
    var users = 0, teachers = 0, fees = 0;
    final c = ProviderContainer(overrides: [
      allUsersProvider.overrideWith((ref, p) async { users++; return []; }),
      adminTeachersProvider.overrideWith((ref) async { teachers++; return []; }),
      feeSummariesProvider.overrideWith((ref, y) async { fees++; return []; }),
    ]);
    addTearDown(c.dispose);
    Future<void> load() async {
      await c.read(allUsersProvider(('student', null)).future);
      await c.read(adminTeachersProvider.future);
      await c.read(feeSummariesProvider('2026-27').future);
    }

    await load();
    await load();
    expect([users, teachers, fees], [1, 1, 1]);
    academicYearChanged(c);
    await load();
    expect([users, teachers, fees], [2, 2, 2]);
  });
}
