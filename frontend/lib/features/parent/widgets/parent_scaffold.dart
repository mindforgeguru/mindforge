import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/providers/school_logo_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/utils/logout_confirm.dart';
import '../../../core/widgets/report_problem_dialog.dart';
import '../../../core/widgets/side_nav.dart';
import '../../../core/widgets/navy_status_inset.dart';
import '../../auth/providers/auth_provider.dart';
import 'child_switcher.dart';
import 'parent_bottom_nav.dart';
import '../../../core/widgets/status_bar_scrim.dart';

/// Responsive scaffold for parent screens.
/// On wide screens (≥ 900 px) shows the dark left sidebar and hides the bottom
/// nav. On mobile shows the existing bottom nav — no change to mobile behaviour.
class ParentScaffold extends ConsumerWidget {
  final PreferredSizeWidget? appBar;
  final Widget body;
  final Widget? floatingActionButton;
  final FloatingActionButtonLocation? floatingActionButtonLocation;
  final Color? backgroundColor;

  /// When `true`, the web branch does NOT wrap the body in
  /// `Center + ConstrainedBox(maxWidth: 600)`. Use for screens that build
  /// their own desktop-wide layout so they fill the browser width.
  final bool wideContent;

  /// Show the child switcher (only appears for a parent with several children).
  /// Off for screens that are not about a child, like Profile and Faculty.
  final bool showChildSwitcher;

  const ParentScaffold({
    super.key,
    this.appBar,
    required this.body,
    this.floatingActionButton,
    this.floatingActionButtonLocation,
    this.backgroundColor,
    this.wideContent = false,
    this.showChildSwitcher = true,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isWide = MediaQuery.of(context).size.width >= 900;
    // The switcher only shows for several children. Without an app bar it is
    // the top of the screen, so it takes the status-bar inset and the body
    // below it (whose header would add the inset again) loses it.
    final multiChild = showChildSwitcher && showsChildSwitcher(ref);
    // Stretch so the switcher's light strip spans the screen; without an app
    // bar it also fills the status-bar inset, so the icons over it go dark.
    final content = multiChild
        ? Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            appBar == null
                ? const AnnotatedRegion<SystemUiOverlayStyle>(
                    value: SystemUiOverlayStyle.dark,
                    child: ColoredBox(
                      color: AppColors.surface,
                      child: SafeArea(bottom: false, child: ChildSwitcher()),
                    ),
                  )
                : const ChildSwitcher(),
            Expanded(
              child: appBar == null
                  ? MediaQuery.removePadding(context: context, removeTop: true, child: body)
                  : body,
            ),
          ])
        : body;

    if (!isWide) {
      return Scaffold(
        appBar: appBar,
        body: appBar == null && !multiChild ? StatusBarScrim(child: content) : content,
        bottomNavigationBar: const ParentBottomNav(),
        floatingActionButton: floatingActionButton,
        floatingActionButtonLocation: floatingActionButtonLocation,
        backgroundColor: backgroundColor,
      );
    }

    // Web: top nav + content area, no bottom nav. Mobile-styled bodies are
    // capped at 600 px and centred so they don't stretch on desktop. Screens
    // that already build a desktop-wide layout opt out with `wideContent`.
    final auth = ref.watch(authProvider);
    // The side nav replaces the app bar here, but not the tabs in it: without
    // them a parent on the web or a wide iPad couldn't reach Pay, Offline
    // Tests, Analysis or Announcements at all (QA 2026-12-19).
    final bar = appBar;
    final tabs = bar is AppBar ? bar.bottom : null;
    final innerBody = wideContent
        ? content
        : Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 600),
              child: content,
            ),
          );
    return Scaffold(
      backgroundColor: backgroundColor ?? const Color(0xFFF0F4F8),
      floatingActionButton: floatingActionButton,
      floatingActionButtonLocation: floatingActionButtonLocation,
      body: Row(
        children: [
          ParentSideNav(auth: auth),
          Expanded(
            child: NavyStatusInset(
              child: Scaffold(
                body: tabs == null
                    ? innerBody
                    : Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Material(
                            color: AppColors.primary,
                            child: Center(
                              heightFactor: 1,
                              child: ConstrainedBox(
                                constraints:
                                    const BoxConstraints(maxWidth: 600),
                                child: tabs,
                              ),
                            ),
                          ),
                          Expanded(child: innerBody),
                        ],
                      ),
                backgroundColor: backgroundColor ?? const Color(0xFFF0F4F8),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

// ─── Parent left navigation sidebar ───────────────────────────────────────────

class ParentSideNav extends ConsumerWidget {
  final AuthState auth;
  const ParentSideNav({super.key, required this.auth});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final currentPath = GoRouterState.of(context).uri.toString();

    SideNavItem item(IconData icon, String label, String suffix, String match) {
      final route = suffix.isEmpty
          ? RouteNames.parentDashboard
          : '${RouteNames.parentDashboard}$suffix';
      final isActive = match.isEmpty
          ? currentPath == RouteNames.parentDashboard
          : currentPath.contains(match);
      return SideNavItem(icon: icon, label: label, route: route, isActive: isActive);
    }

    return SideNav(
      schoolName: auth.schoolName,
      schoolLogoUrl: ref.watch(currentSchoolLogoProvider).valueOrNull,
      username: auth.username ?? 'P',
      profileRoute: '${RouteNames.parentDashboard}/profile',
      onLogout: () => confirmLogout(context, ref),
      onReportProblem: () => showReportProblemDialog(context, ref),
      items: [
        item(Icons.home_outlined, 'Home', '', ''),
        item(Icons.grade_outlined, 'Grades', '/grades', '/grades'),
        item(Icons.how_to_reg_outlined, 'Attendance', '/attendance', '/attendance'),
        item(Icons.calendar_month_outlined, 'Timetable', '/timetable', '/timetable'),
        item(Icons.receipt_long_outlined, 'Fees', '/fees', '/fees'),
        item(Icons.assignment_outlined, 'Homework', '/homework', '/homework'),
        item(Icons.people_outline, 'Faculty', '/faculty', '/faculty'),
      ],
    );
  }
}
