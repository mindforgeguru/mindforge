// Presentations are kept every year (2026-12-22): a teacher uses the old one
// or replaces it on purpose, and only the admin deletes.
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:mindforge/core/api/api_client.dart';
import 'package:mindforge/core/providers/school_logo_provider.dart';
import 'package:mindforge/features/admin/screens/presentations_screen.dart';
import 'package:mindforge/features/teacher/providers/presentation_provider.dart';
import 'package:mindforge/features/teacher/widgets/existing_presentation.dart';
import '../helpers/hold.dart';

Map<String, dynamic> _deck({int teaching = 0}) => {
      'presentation_id': 5, 'status': 'READY', 'grade': 8,
      'subject': 'Physics', 'chapter_name': 'Force', 'total_slides': 32,
      'created_by_username': 'a former teacher',
      'created_at': '2026-12-12T10:00:00Z', 'teaching_count': teaching,
      'adopter_count': teaching, 'completed_count': 0,
    };

class _Api extends ApiClient {
  final deleted = <int>[];
  @override
  Future<void> deletePresentation(int id) async => deleted.add(id);
}

void main() {
  Future<List<DeckChoice?>> ask(WidgetTester t, {int teaching = 0}) async {
    final got = <DeckChoice?>[];
    await t.pumpWidget(MaterialApp(
      home: Builder(
        builder: (c) => TextButton(
          onPressed: () async =>
              got.add(await askOldOrNew(c, _deck(teaching: teaching))),
          child: const Text('go'),
        ),
      ),
    ));
    await t.tap(find.text('go'));
    await t.pumpAndSettle();
    return got;
  }

  testWidgets('one tap uses the old presentation', (t) async {
    final got = await ask(t);
    expect(find.text('32 slides · made by a former teacher on 12 Dec 2026'),
        findsOneWidget);
    expect(find.textContaining('the old one is lost'), findsOneWidget);
    expect(find.textContaining('part-way'), findsNothing);
    await t.tap(find.text('Use this one'));
    await t.pumpAndSettle();
    expect(got, [DeckChoice.useOld]);
  });

  testWidgets('replacing it takes a hold and warns who is using it', (t) async {
    final got = await ask(t, teaching: 2);
    expect(find.textContaining('2 teachers are part-way'), findsOneWidget);
    await holdToConfirm(t, 'Create new');
    await t.pumpAndSettle();
    expect(got, [DeckChoice.createNew]);
  });

  testWidgets('cancel does neither', (t) async {
    final got = await ask(t);
    await t.tap(find.text('Cancel'));
    await t.pumpAndSettle();
    expect(got, [null]);
  });

  testWidgets('the admin deletes after a hold', (t) async {
    final api = _Api();
    final router = GoRouter(routes: [
      GoRoute(path: '/', builder: (_, __) => const AdminPresentationsScreen()),
    ]);
    await t.pumpWidget(ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        currentSchoolProvider.overrideWith((ref) async => null),
        presentationLibraryProvider
            .overrideWith((ref) async => [_deck(teaching: 1)]),
      ],
      child: MaterialApp.router(routerConfig: router),
    ));
    await t.pumpAndSettle();
    expect(find.text('Force'), findsOneWidget);
    await t.tap(find.text('Grade 9'));
    await t.pumpAndSettle();
    expect(find.text('Force'), findsNothing);
    await t.tap(find.text('Grade 8'));
    await t.pumpAndSettle();
    await t.tap(find.byTooltip('Delete Force'));
    await t.pumpAndSettle();
    expect(find.textContaining('1 teacher is teaching from it now'),
        findsOneWidget);
    expect(api.deleted, isEmpty);
    await holdToConfirm(t, 'Delete');
    await t.pumpAndSettle();
    expect(api.deleted, [5]);
  });
}
