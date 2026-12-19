import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/models/timetable.dart';
import 'package:mindforge/core/models/user.dart';
import 'package:mindforge/core/providers/badge_provider.dart';
import 'package:mindforge/core/providers/school_grades_provider.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/core/utils/school_time.dart';
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/timetable_screen.dart';

class _Api extends Fake implements ApiClient {
  final cleared = <Map<String, dynamic>>[];
  final saved = <Map<String, dynamic>>[];

  @override
  void Function([String? reason])? onUnauthorized;

  @override
  Future<void> clearTimetablePeriod(Map<String, dynamic> data) async =>
      cleared.add(data);

  @override
  Future<Map<String, dynamic>> createTimetableSlot(
      Map<String, dynamic> data) async {
    saved.add(data);
    return {...data, 'id': 99};
  }
}

// Period 1 is Social Science, which isn't on iyer's list of subjects.
Future<_Api> _openEditor(WidgetTester tester) async {
  SharedPreferences.setMockInitialValues({});
  final prefs = await SharedPreferences.getInstance();
  final api = _Api();
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(560, 2600); // every period on screen
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(
    overrides: [
      apiClientProvider.overrideWithValue(api),
      sharedPreferencesProvider.overrideWithValue(prefs),
      currentSchoolLogoProvider.overrideWith((ref) async => null),
      schoolGradesProvider.overrideWithValue(const [9]),
      myTimetableProvider.overrideWith((ref) async => []),
      teacherTimetableConfigProvider.overrideWith((ref) async => null),
      teacherDashboardSummaryProvider.overrideWith((ref) async => {}),
      teacherTodayWorkflowProvider.overrideWith((ref) async => {}),
      teachersListProvider.overrideWith((ref) async => [
            UserModel.fromJson({
              'id': 5,
              'username': 'iyer',
              'role': 'teacher',
              'is_active': true,
              'is_approved': true,
              'created_at': '2026-04-01T00:00:00Z',
              'teachable_subjects': ['Physics'],
            }),
          ]),
      teacherTimetableProvider.overrideWith((ref, p) async => [
            TimetableSlotModel(
                id: 1,
                grade: 9,
                slotDate: p.$2,
                periodNumber: 1,
                subject: 'Social Science',
                teacherId: 5,
                isHoliday: false),
          ]),
    ],
    child: MaterialApp.router(
      theme: AppTheme.lightTheme,
      routerConfig: GoRouter(initialLocation: '/teacher/timetable', routes: [
        GoRoute(
            path: '/teacher/timetable',
            builder: (_, __) => const TeacherTimetableScreen()),
      ]),
    ),
  ));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Create / Edit'));
  await tester.pumpAndSettle();
  return api;
}

Future<void> _pick(WidgetTester tester, String from, String to) async {
  await tester.tap(find.text(from).first);
  await tester.pumpAndSettle();
  await tester.tap(find.text(to).last);
  await tester.pumpAndSettle();
}

Future<void> _tapOtherDay(WidgetTester tester) async {
  final now = schoolNow();
  final other = DateTime(
      now.year, now.month, now.weekday == 7 ? now.day - 1 : now.day + 1);
  await tester.tap(find.text('${other.day}'));
  await tester.pumpAndSettle();
}

String get _today => DateFormat('EEE, d MMMM yyyy').format(schoolNow());

void main() {
  testWidgets("a saved subject outside the teacher's list is shown",
      (tester) async {
    await _openEditor(tester);
    expect(find.text('Social Science'), findsOneWidget);
  });

  testWidgets('a period set back to None is taken off the day', (tester) async {
    final api = await _openEditor(tester);
    await _pick(tester, 'Social Science', '— None —');
    await _pick(tester, 'iyer', '— None —');
    await tester.tap(find.text('Update Timetable'));
    await tester.pumpAndSettle();
    expect(api.saved, isEmpty);
    expect(api.cleared.single['period_number'], 1);
    expect(api.cleared.single['expected']['subject'], 'Social Science');
  });

  testWidgets('another day asks before dropping unsaved periods',
      (tester) async {
    await _openEditor(tester);
    await tester.enterText(find.byType(TextFormField).first, 'Bring atlas');
    await tester.pumpAndSettle();

    await _tapOtherDay(tester);
    expect(find.text('Discard changes?'), findsOneWidget);
    await tester.tap(find.text('Keep editing'));
    await tester.pumpAndSettle();
    expect(find.text(_today), findsOneWidget);
    expect(find.text('Bring atlas'), findsOneWidget);

    await _tapOtherDay(tester);
    await tester.tap(find.text('Discard'));
    await tester.pumpAndSettle();
    expect(find.text(_today), findsNothing);
    expect(find.text('Bring atlas'), findsNothing);
  });

  testWidgets('looking at another tab keeps unsaved periods', (tester) async {
    await _openEditor(tester);
    await tester.enterText(find.byType(TextFormField).first, 'Bring atlas');
    await tester.pumpAndSettle();
    await tester.tap(find.text('My Timetable'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Create / Edit'));
    await tester.pumpAndSettle();
    expect(find.text('Bring atlas'), findsOneWidget);
  });

  testWidgets('an untouched day changes without asking', (tester) async {
    await _openEditor(tester);
    await _tapOtherDay(tester);
    expect(find.text('Discard changes?'), findsNothing);
    expect(find.text(_today), findsNothing);
  });
}
