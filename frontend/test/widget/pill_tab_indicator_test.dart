// "Tab Pill Glide" (2026-12-21): every tab bar gets a pill behind the chosen
// tab, set once in the theme, that stretches as it glides.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/core/theme/app_theme.dart';
import 'package:mindforge/core/widgets/pill_tab_indicator.dart';

void main() {
  testWidgets('the theme sets the pill and the elastic glide', (tester) async {
    final t = AppTheme.lightTheme.tabBarTheme;
    expect(t.indicator, isA<PillTabIndicator>());
    expect(t.indicatorAnimation, TabIndicatorAnimation.elastic);
    expect(t.indicatorSize, TabBarIndicatorSize.tab);
    expect(AppTheme.darkTheme.tabBarTheme.indicator, isA<PillTabIndicator>());
  });

  testWidgets('a tab bar like the app\'s draws the pill, and it glides',
      (tester) async {
    // The settings the first test checks are in the app's theme (that theme
    // itself loads a web font, which a widget test can't fetch).
    await tester.pumpWidget(MaterialApp(
      theme: ThemeData(
        tabBarTheme: const TabBarThemeData(
          indicator: PillTabIndicator(),
          indicatorSize: TabBarIndicatorSize.tab,
          indicatorAnimation: TabIndicatorAnimation.elastic,
        ),
      ),
      home: DefaultTabController(
        length: 3,
        child: Scaffold(
          appBar: AppBar(
            // As the app's bars do: their own underline colour, which the
            // theme's pill must still win over.
            bottom: TabBar(
              labelColor: Colors.white,
              indicatorColor: AppColors.accent,
              tabs: const [Tab(text: 'Online'), Tab(text: 'Offline'), Tab(text: 'Completed')],
            ),
          ),
          body: const TabBarView(children: [
            Text('one'), Text('two'), Text('three'),
          ]),
        ),
      ),
    ));
    final bar = find.byType(TabBar);
    expect(bar, paints..rrect(color: Colors.white.withValues(alpha: 0.16)));

    RRect? pill() {
      RRect? found;
      expect(bar, paints..something((m, args) {
        if (m != #drawRRect) return false;
        found = args[0] as RRect;
        return true;
      }));
      return found;
    }

    final first = pill()!;
    await tester.tap(find.text('Completed'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 120));
    final moving = pill()!;
    await tester.pumpAndSettle();
    final last = pill()!;
    expect(last.left, greaterThan(first.left + 100), reason: 'ends on Completed');
    expect(moving.width, greaterThan(first.width + 10),
        reason: 'stretched while gliding');
    expect(last.width, closeTo(first.width, 1));
  });
}
