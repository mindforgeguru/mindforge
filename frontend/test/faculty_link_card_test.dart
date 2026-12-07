import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import 'package:mindforge/core/widgets/faculty_link_card.dart';

void main() {
  // Phones had no way to the Faculty page: it was only in the wide sidebar.
  testWidgets('the dashboard card opens the Faculty page', (tester) async {
    final router = GoRouter(routes: [
      GoRoute(
        path: '/parent',
        builder: (_, __) => const Scaffold(
            body: FacultyLinkCard(route: '/parent/faculty')),
        routes: [
          GoRoute(
              path: 'faculty',
              builder: (_, __) => const Scaffold(body: Text('FACULTY PAGE'))),
        ],
      ),
    ], initialLocation: '/parent');
    await tester.pumpWidget(MaterialApp.router(routerConfig: router));
    await tester.pumpAndSettle();

    expect(find.text('Our Faculty'), findsOneWidget);
    await tester.tap(find.byType(FacultyLinkCard));
    await tester.pumpAndSettle();
    expect(find.text('FACULTY PAGE'), findsOneWidget);
  });
}
