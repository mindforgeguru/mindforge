import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/attendance.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/student/providers/student_provider.dart';
import 'package:mindforge/features/student/screens/attendance_screen.dart';

class _FakeApiClient extends Fake implements ApiClient {
  @override
  void Function([String? reason])? onUnauthorized;
}

Future<void> _pump(WidgetTester tester, {required int total, required int present}) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(1024, 768);
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      apiClientProvider.overrideWithValue(_FakeApiClient()),
      sharedPreferencesProvider.overrideWithValue(prefs),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      studentAttendanceProvider.overrideWith((ref) async => []),
      studentGradeProvider.overrideWith((ref) async => 9),
      studentProfileProvider.overrideWith((ref) async => {}),
      classAttendanceLeaderboardProvider.overrideWith((ref) async => [
            if (total > 0)
              {
                'rank': 1,
                'student_id': 2,
                'username': 'aaditya_krishnamurthy',
                'attendance_percentage': 88.9,
                'is_me': false,
              },
          ]),
      studentAttendanceSummaryProvider.overrideWith(
          (ref) async => AttendanceSummaryModel.fromJson({
                'student_id': 1,
                'total_classes': total,
                'present_count': present,
                'absent_count': total - present,
                'attendance_percentage': total == 0 ? 0 : present * 100 / total,
              })),
    ],
    child: MaterialApp.router(
      theme: AppTheme.lightTheme,
      // The test font is about twice as wide as Poppins.
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context)
            .copyWith(textScaler: const TextScaler.linear(0.55)),
        child: child!,
      ),
      routerConfig: GoRouter(initialLocation: '/student/attendance', routes: [
        GoRoute(
            path: '/student/attendance',
            builder: (_, __) => const StudentAttendanceScreen()),
      ]),
    ),
  ));
  await tester.pumpAndSettle();
}

// Before any attendance was taken a new student read "100.0% Absent" in the
// web layout, and at 1024 px both legends ran out of their cards
// (QA 2026-12-18).
void main() {
  testWidgets('no attendance yet is not 100% absent', (tester) async {
    await _pump(tester, total: 0, present: 0);
    expect(find.textContaining('%  Absent'), findsNothing);
    expect(find.text('0.0%'), findsNothing);
    expect(find.text('No attendance recorded yet'), findsOneWidget);
  });

  testWidgets('with attendance, the percentages are shown', (tester) async {
    await _pump(tester, total: 4, present: 3);
    expect(find.textContaining('25.0%  Absent'), findsOneWidget);
    expect(find.text('No attendance recorded yet'), findsNothing);
  });

  testWidgets('Top Students leaves room for the name', (tester) async {
    await _pump(tester, total: 4, present: 3);
    final name = find.text('aaditya_krishnamurthy');
    expect(tester.getSize(name).width, greaterThan(70));
    // Rounded like the chart above it, not cut down to 88%.
    expect(find.text('89%'), findsOneWidget);
  });
}
