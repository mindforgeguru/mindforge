import 'dart:ui';

import 'package:firebase_core/firebase_core.dart';
import 'firebase_options.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_web_plugins/url_strategy.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'core/router/app_router.dart';
import 'core/services/analytics.dart';
import 'core/services/crash_reporter.dart';
import 'core/services/notification_service.dart';
import 'core/services/pending_route.dart';
import 'core/theme/app_theme.dart';
import 'core/utils/constants.dart';
import 'core/utils/fresh_install.dart';
import 'core/providers/badge_provider.dart';
import 'core/widgets/realtime_sync.dart';
import 'features/auth/providers/auth_provider.dart';
import 'features/student/providers/xp_provider.dart';

/// Makes every scroll view respond to trackpad and mouse wheel gestures,
/// not just touch. Applied once at the app root.
class _AppScrollBehavior extends MaterialScrollBehavior {
  @override
  Set<PointerDeviceKind> get dragDevices => {
        PointerDeviceKind.touch,
        PointerDeviceKind.mouse,
        PointerDeviceKind.trackpad,
        PointerDeviceKind.stylus,
      };
}


void main() async {
  usePathUrlStrategy(); // Clean URLs on web (no #)
  WidgetsFlutterBinding.ensureInitialized();

  // Cap the image cache so it doesn't grow unbounded as users navigate
  // between screens with profile photos, attachments, etc.
  // 100 images / 80 MB is generous but prevents the OOM-then-freeze pattern.
  PaintingBinding.instance.imageCache.maximumSize = 100;
  PaintingBinding.instance.imageCache.maximumSizeBytes = 80 * 1024 * 1024;

  // Firebase core init is awaited so the FCM token is available by the time
  // the user logs in. It's fast (~100 ms) and safe to await.
  // NotificationService.initialize() is fire-and-forget because requesting
  // notification permission can show a system dialog that hangs on iOS simulator.
  try {
    await Firebase.initializeApp(
      options: DefaultFirebaseOptions.currentPlatform,
    );
    await CrashReporter.init();
    await Analytics.init();
    // Kick off permission request + listener setup in the background.
    NotificationService.initialize().catchError((e) {
      debugPrint('NotificationService init error: $e');
    });
  } catch (e) {
    debugPrint('Firebase.initializeApp error: $e');
  }

  // Framework + async errors → Crashlytics. PlatformDispatcher.onError catches
  // uncaught async errors without needing runZonedGuarded.
  FlutterError.onError = CrashReporter.recordFlutterError;
  PlatformDispatcher.instance.onError = (error, stack) {
    CrashReporter.recordError(error, stack, fatal: true);
    return true;
  };

  final prefs = await SharedPreferences.getInstance();
  // iOS keeps the Keychain (tokens) across app deletion; clear it on the
  // first launch of a fresh install so a reinstall starts signed out.
  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.iOS) {
    await clearSecureStorageOnFreshInstall(
        prefs, () => const FlutterSecureStorage().deleteAll());
  }
  runApp(
    ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
      ],
      child: const MindForgeApp(),
    ),
  );
}

class MindForgeApp extends ConsumerStatefulWidget {
  const MindForgeApp({super.key});

  @override
  ConsumerState<MindForgeApp> createState() => _MindForgeAppState();
}

class _MindForgeAppState extends ConsumerState<MindForgeApp> {
  final _pendingRoute = PendingRoute();

  void _openNotificationRoute(String route) {
    final now = _pendingRoute.offer(
        route, signedIn: ref.read(authProvider).token != null);
    if (now != null) ref.read(appRouterProvider).go(now);
  }

  @override
  void initState() {
    super.initState();

    // A tapped notification's screen waits until the saved sign-in is back:
    // on a cold start it is restored after the first frame, and opening the
    // screen before that bounced the user to login and then home.
    ref.listenManual<AuthState>(authProvider, (_, next) {
      final route = _pendingRoute.onAuthChanged(signedIn: next.token != null);
      if (route != null) ref.read(appRouterProvider).go(route);
    });

    // Listen for notification taps that happen while the app is running.
    NotificationService.routeStream.listen(_openNotificationRoute);

    // If the app was launched from a killed state by a notification tap,
    // navigate once the router is ready (after the first frame).
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final launchRoute = NotificationService.consumeLaunchRoute();
      if (launchRoute != null) _openNotificationRoute(launchRoute);
    });
  }

  @override
  Widget build(BuildContext context) {
    final router = ref.watch(appRouterProvider);

    // Sync the runtime palette into AppColors. When the student picks a
    // different theme this rebuild fires, AppColors getters return the new
    // values, AppTheme.lightTheme recomputes from those getters, and every
    // descendant rebuilds with the swapped colors.
    final palette = ref.watch(currentPaletteProvider);
    AppColors.applyPalette(palette);

    return MaterialApp.router(
      title: AppConstants.appName,
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      darkTheme: AppTheme.darkTheme,
      themeMode: ThemeMode.light,
      scrollBehavior: _AppScrollBehavior(),
      routerConfig: router,
      // Clamp OS text scale so accessibility settings don't break layouts.
      builder: (context, child) {
        final mq = MediaQuery.of(context);
        return MediaQuery(
          data: mq.copyWith(
            textScaler: mq.textScaler.clamp(
              minScaleFactor: 0.85,
              maxScaleFactor: 1.1,
            ),
          ),
          // Every screen opens on a navy header or app bar, so the status
          // bar's clock and icons are white by default. Without this, a
          // session restored straight into a dashboard drew them dark on navy.
          // The splash (white) sets its own dark style.
          child: AnnotatedRegion<SystemUiOverlayStyle>(
            value: SystemUiOverlayStyle.light
                .copyWith(statusBarColor: Colors.transparent),
            // Above the router, so live updates reach every screen instead
            // of only whichever dashboard happens to be mounted.
            child: RealtimeSync(child: child!),
          ),
        );
      },
    );
  }
}
