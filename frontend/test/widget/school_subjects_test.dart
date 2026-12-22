// The admin's subject list (2026-12-22): each subject once, per grade, and
// teachers only pick from it.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/core/providers/school_subjects_provider.dart';
import 'package:mindforge/core/utils/constants.dart';
import 'package:mindforge/features/admin/widgets/subjects_card.dart';

Map<String, dynamic> _s(String name, [List<int> grades = const [8, 9, 10]]) =>
    {'name': name, 'grades': grades};

class _Api extends ApiClient {
  _Api(this.list);
  List<Map<String, dynamic>> list;
  Object? failWith;
  List<SchoolSubject>? expected;

  @override
  Future<void> setSchoolSubjects(List<SchoolSubject> subjects,
      {required List<SchoolSubject> expected}) async {
    if (failWith != null) throw failWith!;
    this.expected = expected;
    list = [for (final s in subjects) s.toJson()];
  }
}

Future<_Api> _pump(WidgetTester t, List<Map<String, dynamic>> list) async {
  SharedPreferences.setMockInitialValues({});
  final api = _Api(list);
  await t.pumpWidget(ProviderScope(
    overrides: [
      apiClientProvider.overrideWithValue(api),
      currentSchoolProvider.overrideWith((ref) async => {
            'id': 1, 'grades_offered': [8, 9, 10], 'subjects': api.list,
          }),
    ],
    child: const MaterialApp(
        home: Scaffold(body: SingleChildScrollView(child: SubjectsCard()))),
  ));
  await t.pumpAndSettle();
  return api;
}

void main() {
  test('a grade lists only its own subjects, and each once', () {
    final list = subjectsOffered({
      'subjects': [_s('Hindi', [9]), _s('Physics'), _s('Hindi', [8])],
    });
    expect(subjectNames(list), ['Hindi', 'Physics']);
    expect(subjectNames(list, grade: 8), ['Physics']);
    expect(subjectForGrade(list, 'Hindi', 9), 'Hindi');
    expect(subjectForGrade(list, 'Hindi', 8), isNull);
  });

  test('an older server, or no school yet, gives the app\'s own list', () {
    expect(subjectNames(subjectsOffered(null)), AppConstants.subjects);
    expect(subjectNames(subjectsOffered({'id': 1})), AppConstants.subjects);
  });

  test('a removed subject still selected stays pickable', () {
    expect(pickableSubjects(['Physics'], keep: 'Hindi'), ['Hindi', 'Physics']);
    expect(pickableSubjects(['Physics'], keep: 'Physics'), ['Physics']);
  });

  testWidgets('adding a subject for some grades', (t) async {
    final api = await _pump(t, [_s('Physics')]);
    await t.tap(find.text('Add subject'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField), '  Hindi ');
    await t.tap(find.widgetWithText(FilterChip, 'Grade 8'));
    await t.pump();
    await t.tap(find.text('Add'));
    await t.pumpAndSettle();
    expect(api.list, [_s('Physics'), _s('Hindi', [9, 10])]);
    expect(api.expected!.map((s) => s.name), ['Physics']);
    expect(find.text('Hindi'), findsOneWidget);
    expect(find.text('Grades 9, 10'), findsOneWidget);
  });

  testWidgets('a refusal is shown in the box, with what was typed', (t) async {
    final api = await _pump(t, [_s('Physics')]);
    api.failWith = Exception('refused');
    await t.tap(find.text('Add subject'));
    await t.pumpAndSettle();
    await t.enterText(find.byType(TextField), 'physics');
    await t.pump();
    await t.tap(find.text('Add'));
    await t.pumpAndSettle();
    expect(find.byType(AlertDialog), findsOneWidget);
    expect(find.text('physics'), findsOneWidget);
    expect(api.list, [_s('Physics')]);
  });

  testWidgets('no name, or no grade, cannot be saved', (t) async {
    await _pump(t, [_s('Physics')]);
    FilledButton button(String label) =>
        t.widget<FilledButton>(find.widgetWithText(FilledButton, label));
    await t.tap(find.text('Add subject'));
    await t.pumpAndSettle();
    expect(button('Add').onPressed, isNull);
    await t.tap(find.text('Cancel'));
    await t.pumpAndSettle();
    await t.tap(find.text('Physics'));
    await t.pumpAndSettle();
    for (final g in [8, 9, 10]) {
      await t.tap(find.widgetWithText(FilterChip, 'Grade $g'));
    }
    await t.pump();
    expect(button('Save').onPressed, isNull);
  });

  testWidgets('removing asks first and says old work is kept', (t) async {
    final api = await _pump(t, [_s('Physics'), _s('Hindi')]);
    await t.tap(find.byTooltip('Remove Hindi'));
    await t.pumpAndSettle();
    expect(find.textContaining('are kept'), findsOneWidget);
    await t.tap(find.text('Remove'));
    await t.pumpAndSettle();
    expect(api.list, [_s('Physics')]);
  });
}
