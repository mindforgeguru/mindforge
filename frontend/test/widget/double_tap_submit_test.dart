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
import 'package:mindforge/features/teacher/providers/teacher_provider.dart';
import 'package:mindforge/features/teacher/screens/broadcast_screen.dart';

class _Api extends Fake implements ApiClient {
  int sent = 0;
  final reply = Completer<Map<String, dynamic>>();

  @override
  void Function([String? reason])? onUnauthorized;

  @override
  Future<Map<String, dynamic>> sendBroadcast(Map<String, dynamic> data) {
    sent++;
    return reply.future;
  }
}

// Two quick taps on Send posted twice: the button is only disabled on the next
// redraw. The server refused the second, so a broadcast that went out was
// reported as "Failed: That message was just sent." (QA 2026-12-19).
void main() {
  testWidgets('two quick taps on Send send one broadcast', (tester) async {
    SharedPreferences.setMockInitialValues({});
    final prefs = await SharedPreferences.getInstance();
    final api = _Api();
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(500, 900);
    addTearDown(tester.view.reset);
    await tester.pumpWidget(ProviderScope(
      overrides: [
        apiClientProvider.overrideWithValue(api),
        sharedPreferencesProvider.overrideWithValue(prefs),
        currentSchoolLogoProvider.overrideWith((ref) async => null),
        teacherBroadcastsProvider.overrideWith((ref) async => []),
      ],
      child: MaterialApp.router(
        theme: AppTheme.lightTheme,
        routerConfig: GoRouter(initialLocation: '/teacher/broadcasts', routes: [
          GoRoute(
              path: '/teacher/broadcasts',
              builder: (_, __) => const TeacherBroadcastScreen()),
        ]),
      ),
    ));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Send New Broadcast'));
    await tester.pumpAndSettle();
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), 'Sports day');
    await tester.enterText(fields.at(1), 'On Saturday');
    await tester.pump();

    final send = find.widgetWithText(FilledButton, 'Send');
    await tester.tap(send);
    await tester.tap(send); // before the button has been redrawn as disabled
    expect(api.sent, 1);

    api.reply.complete({});
    await tester.pumpAndSettle();
    expect(find.text('Broadcast sent!'), findsOneWidget);
    expect(find.textContaining('Failed'), findsNothing);
  });
}
