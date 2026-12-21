import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/features/admin/providers/admin_provider.dart';
import 'package:mindforge/features/admin/screens/academic_year_screen.dart';
import '../helpers/hold.dart';

class _Api extends Fake implements ApiClient {
  final reply = Completer<Map<String, dynamic>>();
  int starts = 0;

  @override
  void Function([String? reason])? onUnauthorized;

  @override
  Future<Map<String, dynamic>> startNewAcademicYear({int? expectedYearId}) {
    starts++;
    return reply.future;
  }
}

const _year = {
  'id': 5,
  'year_label': '2026-27',
  'next_year_label': '2027-28',
  'is_current': true,
  'started_at': '2026-04-01T00:00:00Z',
};

Future<_Api> _open(WidgetTester tester,
    {required Future<Map<String, dynamic>?> Function() current}) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  final api = _Api();
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(560, 1200);
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      apiClientProvider.overrideWithValue(api),
      sharedPreferencesProvider.overrideWithValue(prefs),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      academicYearsProvider.overrideWith((ref) async => [_year]),
      currentAcademicYearProvider.overrideWith((ref) => current()),
    ],
    child: MaterialApp.router(
      theme: AppTheme.lightTheme,
      routerConfig: GoRouter(initialLocation: '/admin/academic-year', routes: [
        GoRoute(
            path: '/admin/academic-year',
            builder: (_, __) => const AdminAcademicYearScreen()),
      ]),
    ),
  ));
  await tester.pumpAndSettle();
  return api;
}

void main() {
  testWidgets('the button shows the new year being started, once',
      (tester) async {
    final api = await _open(tester, current: () async => _year);
    await tester.tap(find.text('Start New Academic Year'));
    await tester.pumpAndSettle();
    await holdToConfirm(tester, 'Start New Year');
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.text('Starting the new year…'), findsOneWidget);
    await tester.tap(find.text('Starting the new year…'));
    await tester.pump(const Duration(milliseconds: 500));
    expect(find.byType(AlertDialog), findsNothing);
    expect(api.starts, 1);

    api.reply.complete({'year_label': '2027-28'});
    await tester.pumpAndSettle();
    expect(find.text('Start New Academic Year'), findsOneWidget);
  });

  testWidgets("a failed load doesn't offer to start the first year",
      (tester) async {
    await _open(tester, current: () async => throw Exception('offline'));
    expect(find.text('Start First Academic Year'), findsNothing);
  });
}
