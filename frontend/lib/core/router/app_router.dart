import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../services/analytics.dart';
import '../utils/constants.dart';
import '../../features/auth/providers/auth_provider.dart';
import '../../features/auth/screens/login_screen.dart';
import '../../features/auth/screens/splash_screen.dart';
import '../../features/teacher/screens/dashboard_screen.dart' as teacher;
import '../../features/teacher/screens/attendance_screen.dart' as teacher;
import '../../features/teacher/screens/timetable_screen.dart' as teacher;
import '../../features/teacher/screens/grade_screen.dart' as teacher;
import '../../features/teacher/screens/test_screen.dart' as teacher;
import '../../features/teacher/screens/profile_screen.dart' as teacher;
import '../../features/teacher/screens/homework_screen.dart' as teacher;
import '../../features/teacher/screens/homework_completion_screen.dart' as teacher;
import '../../features/teacher/screens/broadcast_screen.dart' as teacher;
import '../../features/teacher/screens/database_screen.dart' as teacher;
import '../../features/teacher/screens/auto_presentation_list_screen.dart' as teacher;
import '../../features/teacher/screens/auto_presentation_upload_screen.dart' as teacher;
import '../../features/teacher/screens/auto_presentation_view_screen.dart' as teacher;
import '../../features/student/screens/dashboard_screen.dart' as student;
import '../../features/student/screens/attendance_screen.dart' as student;
import '../../features/student/screens/timetable_screen.dart' as student;
import '../../features/student/screens/grade_screen.dart' as student;
import '../../features/student/screens/test_screen.dart' as student;
import '../../features/student/screens/test_attempt_screen.dart' as student;
import '../../features/student/screens/test_review_screen.dart' as student;
import '../../features/student/screens/profile_screen.dart' as student;
import '../../features/student/screens/homework_screen.dart' as student;
import '../../features/student/screens/broadcasts_screen.dart' as student;
import '../../features/student/screens/fees_screen.dart' as student;
import '../../features/student/screens/faculty_screen.dart' as student;
import '../../features/student/screens/xp_dashboard_screen.dart' as student;
import '../../features/student/screens/leaderboard_screen.dart' as student;
import '../../features/parent/screens/dashboard_screen.dart' as parent;
import '../../features/parent/screens/attendance_screen.dart' as parent;
import '../../features/parent/screens/timetable_screen.dart' as parent;
import '../../features/parent/screens/grade_screen.dart' as parent;
import '../../features/parent/screens/fees_screen.dart' as parent;
import '../../features/parent/screens/profile_screen.dart' as parent;
import '../../features/parent/screens/homework_screen.dart' as parent;
import '../../features/parent/screens/faculty_screen.dart' as parent;
import '../../features/owner/screens/owner_dashboard_screen.dart' as owner;
import '../../features/admin/screens/dashboard_screen.dart' as admin;
import '../../features/admin/screens/fees_screen.dart' as admin;
import '../../features/admin/screens/timetable_screen.dart' as admin;
import '../../features/admin/screens/users_screen.dart' as admin;
import '../../features/admin/screens/teachers_screen.dart' as admin;
import '../../features/admin/screens/profile_screen.dart' as admin;
import '../../features/admin/screens/feedback_screen.dart' as admin;
import '../../features/admin/screens/broadcasts_screen.dart' as admin;
import '../../features/admin/screens/academic_year_screen.dart';
import '../../features/admin/screens/school_logo_screen.dart' as admin;
import '../../features/admin/screens/presentations_screen.dart';
import '../../features/admin/screens/reports_screen.dart';

/// Shared page transition: fast fade+slide up (iOS-style feel on Android too).
CustomTransitionPage<void> _slidePage(Widget child) => CustomTransitionPage<void>(
  child: child,
  transitionDuration: const Duration(milliseconds: 220),
  reverseTransitionDuration: const Duration(milliseconds: 180),
  transitionsBuilder: (_, animation, secondaryAnimation, child) {
    return FadeTransition(
      opacity: CurvedAnimation(parent: animation, curve: Curves.easeOut),
      child: SlideTransition(
        position: Tween<Offset>(
          begin: const Offset(0, 0.04),
          end: Offset.zero,
        ).animate(CurvedAnimation(parent: animation, curve: Curves.easeOut)),
        child: child,
      ),
    );
  },
);

// ─── RouterNotifier ───────────────────────────────────────────────────────────
// A ChangeNotifier that tells GoRouter to re-run redirect whenever auth changes.
// This keeps a single GoRouter instance alive (no more router recreation).

/// Each role's home/dashboard route, used both for the post-login redirect
/// and to bounce a user out of a section that doesn't belong to their role.
/// An unknown or null role resolves to the login route — the guard fails
/// closed rather than guessing a home.
String _homeFor(String? role) {
  switch (role) {
    case 'teacher':
      return RouteNames.teacherDashboard;
    case 'student':
      return RouteNames.studentDashboard;
    case 'parent':
      return RouteNames.parentDashboard;
    case 'admin':
      return RouteNames.adminDashboard;
    case 'owner':
      return RouteNames.ownerDashboard;
    default:
      return RouteNames.login;
  }
}

/// Top-level path prefix owned by each role. Every authenticated route lives
/// under exactly one of these, so a prefix check is enough to enforce
/// role-based access for all nested routes.
const Map<String, String> _sectionPrefixes = {
  'teacher': RouteNames.teacherDashboard, // '/teacher'
  'student': RouteNames.studentDashboard, // '/student'
  'parent': RouteNames.parentDashboard, // '/parent'
  'admin': RouteNames.adminDashboard, // '/admin'
  'owner': RouteNames.ownerDashboard, // '/owner'
};

/// Pure routing policy: given the auth state and a location, return the path to
/// redirect to, or null to allow the location as-is.
///
/// Extracted from [_RouterNotifier] so the access rules can be exercised
/// without pumping the whole app (Firebase, the API client, every screen). On
/// Flutter web every one of these paths is reachable by typing it into the URL
/// bar, so this is the app's answer to a "deep link" — which is exactly why it
/// is worth pinning with tests.
///
/// It is a UX guard, **not** the security boundary. Even if it let a student
/// reach `/admin`, the admin screens call admin-only endpoints the backend
/// rejects (see `get_current_admin` and the server-side authorization tests).
/// Its job is to stop a logged-out or wrong-role user landing on a screen that
/// would only render errors — and to keep that from regressing silently.
String? resolveRouteRedirect({
  required bool isLoggedIn,
  required String? role,
  required String location,
}) {
  final isLoginRoute = location == RouteNames.login;
  final isSplash = location == RouteNames.splash;

  // Let the splash screen handle its own navigation.
  if (isSplash) return null;

  if (!isLoggedIn && !isLoginRoute) return RouteNames.login;
  if (isLoggedIn && isLoginRoute) return _homeFor(role);

  // Role-based section guard: each role owns one top-level prefix. A logged-in
  // user who lands on another role's section (e.g. a student typing
  // /admin/users into the web URL bar) is bounced to their own home. The
  // trailing-slash check avoids matching a hypothetical sibling route like
  // /studentportal against the /student prefix.
  if (isLoggedIn) {
    // The router matches paths whatever their case, so "/Admin/users" opened
    // the admin screens for a student; compare the same way.
    final path = location.toLowerCase();
    for (final entry in _sectionPrefixes.entries) {
      final inThisSection =
          path == entry.value || path.startsWith('${entry.value}/');
      if (inThisSection && role != entry.key) {
        return _homeFor(role);
      }
    }
  }
  return null;
}

class _RouterNotifier extends ChangeNotifier {
  final Ref _ref;
  _RouterNotifier(this._ref) {
    _ref.listen<AuthState>(authProvider, (_, __) => notifyListeners());
  }

  String? redirect(BuildContext context, GoRouterState state) {
    final authState = _ref.read(authProvider);
    return resolveRouteRedirect(
      isLoggedIn: authState.token != null,
      role: authState.role,
      location: state.matchedLocation,
    );
  }
}

final _routerNotifierProvider = Provider<_RouterNotifier>((ref) {
  final notifier = _RouterNotifier(ref);
  ref.onDispose(notifier.dispose);
  return notifier;
});

final appRouterProvider = Provider<GoRouter>((ref) {
  final notifier = ref.watch(_routerNotifierProvider);

  late final GoRouter router;
  String? lastLoggedPath;
  // _slidePage returns CustomTransitionPages without a name, so the built-in
  // FirebaseAnalyticsObserver can't attribute most navigations. Listen to
  // routerDelegate instead and emit a screen_view with the URL path.
  router = GoRouter(
    initialLocation: RouteNames.splash,
    refreshListenable: notifier,
    redirect: notifier.redirect,
    observers: [Analytics.observer],
    routes: [
      // ── Splash ────────────────────────────────────────────────────────────
      GoRoute(
        path: RouteNames.splash,
        builder: (_, __) => const SplashScreen(),
      ),

      // ── Auth ──────────────────────────────────────────────────────────────
      GoRoute(
        path: RouteNames.login,
        pageBuilder: (_, __) => _slidePage(const LoginScreen()),
      ),

      // ── Owner ─────────────────────────────────────────────────────────────
      GoRoute(
        path: RouteNames.ownerDashboard,
        pageBuilder: (_, __) => _slidePage(const owner.OwnerDashboardScreen()),
      ),

      // ── Teacher ───────────────────────────────────────────────────────────
      GoRoute(
        path: RouteNames.teacherDashboard,
        pageBuilder: (_, __) => _slidePage(const teacher.TeacherDashboardScreen()),
        routes: [
          GoRoute(
            path: 'attendance',
            pageBuilder: (_, __) => _slidePage(const teacher.TeacherAttendanceScreen()),
          ),
          GoRoute(
            path: 'timetable',
            pageBuilder: (_, __) => _slidePage(const teacher.TeacherTimetableScreen()),
          ),
          GoRoute(
            path: 'grades',
            pageBuilder: (_, __) => _slidePage(const teacher.TeacherGradeScreen()),
          ),
          GoRoute(
            path: 'tests',
            pageBuilder: (_, state) => _slidePage(teacher.TeacherTestScreen(
                startOnOffline: state.uri.queryParameters['tab'] == 'offline')),
          ),
          GoRoute(
            path: 'profile',
            pageBuilder: (_, __) => _slidePage(const teacher.TeacherProfileScreen()),
          ),
          GoRoute(
            path: 'homework',
            pageBuilder: (_, __) => _slidePage(const teacher.TeacherHomeworkScreen()),
            routes: [
              GoRoute(
                path: ':hwId/completions',
                // Guard against a non-numeric id in the URL (web): bounce to
                // the teacher home instead of throwing in the page builder.
                redirect: (_, state) =>
                    int.tryParse(state.pathParameters['hwId'] ?? '') == null
                        ? RouteNames.teacherDashboard
                        : null,
                pageBuilder: (_, state) {
                  final hwId = int.parse(state.pathParameters['hwId']!);
                  return _slidePage(
                    teacher.TeacherHomeworkCompletionScreen(homeworkId: hwId),
                  );
                },
              ),
            ],
          ),
          GoRoute(
            path: 'broadcasts',
            pageBuilder: (_, __) => _slidePage(const teacher.TeacherBroadcastScreen()),
          ),
          GoRoute(
            path: 'database',
            pageBuilder: (_, state) => _slidePage(teacher.TeacherDatabaseScreen(
              initialTab:
                  int.tryParse(state.uri.queryParameters['tab'] ?? '') ?? 0,
            )),
          ),
          GoRoute(
            path: 'presentations',
            pageBuilder: (_, __) =>
                _slidePage(const teacher.AutoPresentationListScreen()),
            routes: [
              GoRoute(
                path: 'upload',
                pageBuilder: (_, __) =>
                    _slidePage(const teacher.AutoPresentationUploadScreen()),
              ),
              GoRoute(
                path: ':presentationId',
                redirect: (_, state) =>
                    int.tryParse(
                                state.pathParameters['presentationId'] ?? '') ==
                            null
                        ? RouteNames.teacherDashboard
                        : null,
                pageBuilder: (_, state) => _slidePage(
                  teacher.AutoPresentationViewScreen(
                    presentationId: int.parse(
                      state.pathParameters['presentationId']!,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ],
      ),

      // ── Student ───────────────────────────────────────────────────────────
      GoRoute(
        path: RouteNames.studentDashboard,
        pageBuilder: (_, __) => _slidePage(const student.StudentDashboardScreen()),
        routes: [
          GoRoute(
            path: 'attendance',
            pageBuilder: (_, __) => _slidePage(const student.StudentAttendanceScreen()),
          ),
          GoRoute(
            path: 'timetable',
            pageBuilder: (_, __) => _slidePage(const student.StudentTimetableScreen()),
          ),
          GoRoute(
            path: 'grades',
            pageBuilder: (_, __) => _slidePage(const student.StudentGradeScreen()),
          ),
          GoRoute(
            path: 'tests',
            pageBuilder: (_, __) => _slidePage(const student.StudentTestScreen()),
          ),
          GoRoute(
            path: 'tests/:testId/attempt',
            redirect: (_, state) =>
                int.tryParse(state.pathParameters['testId'] ?? '') == null
                    ? RouteNames.studentDashboard
                    : null,
            pageBuilder: (_, state) {
              final testId = int.parse(state.pathParameters['testId']!);
              return _slidePage(student.TestAttemptScreen(testId: testId));
            },
          ),
          GoRoute(
            path: 'tests/:testId/review',
            redirect: (_, state) =>
                int.tryParse(state.pathParameters['testId'] ?? '') == null
                    ? RouteNames.studentDashboard
                    : null,
            pageBuilder: (_, state) {
              final testId = int.parse(state.pathParameters['testId']!);
              return _slidePage(student.TestReviewScreen(testId: testId));
            },
          ),
          GoRoute(
            path: 'profile',
            pageBuilder: (_, __) => _slidePage(const student.StudentProfileScreen()),
          ),
          GoRoute(
            path: 'homework',
            pageBuilder: (_, __) => _slidePage(const student.StudentHomeworkScreen()),
          ),
          GoRoute(
            path: 'broadcasts',
            pageBuilder: (_, __) => _slidePage(const student.StudentBroadcastsScreen()),
          ),
          GoRoute(
            path: 'fees',
            pageBuilder: (_, __) => _slidePage(const student.StudentFeesScreen()),
          ),
          GoRoute(
            path: 'faculty',
            pageBuilder: (_, __) => _slidePage(const student.StudentFacultyScreen()),
          ),
          GoRoute(
            path: 'xp',
            pageBuilder: (_, __) => _slidePage(const student.XpDashboardScreen()),
            routes: [
              GoRoute(
                path: 'leaderboard',
                pageBuilder: (_, __) =>
                    _slidePage(const student.LeaderboardScreen()),
              ),
            ],
          ),
        ],
      ),

      // ── Parent ────────────────────────────────────────────────────────────
      GoRoute(
        path: RouteNames.parentDashboard,
        pageBuilder: (_, __) => _slidePage(const parent.ParentDashboardScreen()),
        routes: [
          GoRoute(
            path: 'attendance',
            pageBuilder: (_, __) => _slidePage(const parent.ParentAttendanceScreen()),
          ),
          GoRoute(
            path: 'timetable',
            pageBuilder: (_, __) => _slidePage(const parent.ParentTimetableScreen()),
          ),
          GoRoute(
            path: 'grades',
            pageBuilder: (_, __) => _slidePage(const parent.ParentGradeScreen()),
          ),
          GoRoute(
            path: 'fees',
            pageBuilder: (_, __) => _slidePage(const parent.ParentFeesScreen()),
          ),
          GoRoute(
            path: 'profile',
            pageBuilder: (_, __) => _slidePage(const parent.ParentProfileScreen()),
          ),
          GoRoute(
            path: 'homework',
            pageBuilder: (_, state) {
              final tab =
                  int.tryParse(state.uri.queryParameters['tab'] ?? '0') ?? 0;
              return _slidePage(parent.ParentHomeworkScreen(initialTab: tab));
            },
          ),
          GoRoute(
            path: 'faculty',
            pageBuilder: (_, __) => _slidePage(const parent.ParentFacultyScreen()),
          ),
        ],
      ),

      // ── Admin ─────────────────────────────────────────────────────────────
      GoRoute(
        path: RouteNames.adminDashboard,
        pageBuilder: (_, __) => _slidePage(const admin.AdminDashboardScreen()),
        routes: [
          GoRoute(
            path: 'fees',
            pageBuilder: (_, state) => _slidePage(admin.AdminFeesScreen(
              initialTab:
                  int.tryParse(state.uri.queryParameters['tab'] ?? '') ?? 0,
            )),
          ),
          GoRoute(
            path: 'timetable',
            pageBuilder: (_, __) => _slidePage(const admin.AdminTimetableScreen()),
          ),
          GoRoute(
            path: 'users',
            pageBuilder: (_, __) => _slidePage(const admin.AdminUsersScreen()),
          ),
          GoRoute(
            path: 'teachers',
            pageBuilder: (_, __) => _slidePage(const admin.AdminTeachersScreen()),
          ),
          GoRoute(
            path: 'profile',
            pageBuilder: (_, __) => _slidePage(const admin.AdminProfileScreen()),
          ),
          GoRoute(
            path: 'academic-year',
            pageBuilder: (_, __) => _slidePage(const AdminAcademicYearScreen()),
          ),
          GoRoute(
            path: 'school-logo',
            pageBuilder: (_, __) =>
                _slidePage(const admin.AdminSchoolLogoScreen()),
          ),
          GoRoute(
            path: 'presentations',
            pageBuilder: (_, __) =>
                _slidePage(const AdminPresentationsScreen()),
          ),
          GoRoute(
            path: 'reports',
            pageBuilder: (_, __) => _slidePage(const AdminReportsScreen()),
          ),
          GoRoute(
            path: 'feedback',
            pageBuilder: (_, __) => _slidePage(const admin.AdminFeedbackScreen()),
          ),
          GoRoute(
            path: 'broadcasts',
            pageBuilder: (_, __) => _slidePage(const admin.AdminBroadcastsScreen()),
          ),
        ],
      ),
    ],
  );

  router.routerDelegate.addListener(() {
    final path = router.routerDelegate.currentConfiguration.uri.path;
    if (path.isNotEmpty && path != lastLoggedPath) {
      lastLoggedPath = path;
      Analytics.logScreenView(path);
    }
  });

  return router;
});
