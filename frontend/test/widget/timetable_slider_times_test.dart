import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/timetable.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/core/utils/unsaved_guard.dart';
import 'package:mindforge/features/admin/providers/admin_provider.dart';
import 'package:mindforge/features/admin/screens/timetable_screen.dart';

class _Api extends Fake implements ApiClient {
  @override
  void Function([String? reason])? onUnauthorized;
}

void main() {
  // QA 2026-12-19: 3 periods → 2 → 3 moved period 3 to a default time.
  testWidgets('sliding the periods down and back keeps their times',
      (tester) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(560, 1800);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(_Api()),
        sharedPreferencesProvider.overrideWithValue(prefs),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        currentSchoolProvider.overrideWith((ref) async => null),
        schoolGradesProvider.overrideWithValue(const [8, 9]),
        timetableConfigProvider
            .overrideWith((ref) async => TimetableConfigModel.fromJson({
                  'id': 1,
                  'periods_per_day': 3,
                  'enable_weekends': false,
                  'period_times': [
                    {'period': 1, 'start': '09:00', 'end': '09:45'},
                    {'period': 2, 'start': '10:00', 'end': '10:45'},
                    {'period': 3, 'start': '14:10', 'end': '14:50'},
                  ],
                  'updated_at': '2026-12-19T00:00:00Z',
                })),
      ],
      child: MaterialApp.router(
        theme: AppTheme.lightTheme,
        routerConfig: GoRouter(initialLocation: '/admin/timetable', routes: [
          GoRoute(
              path: '/admin/timetable',
              builder: (_, __) => const AdminTimetableScreen()),
        ]),
      ),
    ));
    await tester.pumpAndSettle();
    expect(find.text('14:10'), findsOneWidget);

    tester.widget<Slider>(find.byType(Slider)).onChanged!(2);
    await tester.pumpAndSettle();
    expect(find.text('14:10'), findsNothing);
    tester.widget<Slider>(find.byType(Slider)).onChanged!(3);
    await tester.pumpAndSettle();
    expect(find.text('14:10'), findsOneWidget);
    expect(find.text('14:50'), findsOneWidget);
    // Back where it started: nothing to save, nothing to warn about.
    expect(await mayLeave(), isTrue);
  });
}
