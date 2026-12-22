import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_fonts/google_fonts.dart';

import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/utils/reload_failed.dart';
import '../../../core/providers/school_logo_provider.dart';
import '../../../core/utils/logout_confirm.dart';
import '../../../core/utils/responsive.dart';
import '../../../core/widgets/report_problem_dialog.dart';
import '../../auth/providers/auth_provider.dart';
import '../../../core/models/user.dart';
import '../providers/admin_provider.dart';
import '../widgets/admin_scaffold.dart';
import '../widgets/setup_road_card.dart';
import '../../../core/widgets/school_logo.dart';

class AdminDashboardScreen extends ConsumerStatefulWidget {
  const AdminDashboardScreen({super.key});

  @override
  ConsumerState<AdminDashboardScreen> createState() => _AdminDashboardScreenState();
}

class _AdminDashboardScreenState extends ConsumerState<AdminDashboardScreen>
    with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  // Debounce brief resume/pause flaps from notifications or system overlays.
  DateTime? _lastPausedAt;

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (kIsWeb) return;
    if (state == AppLifecycleState.paused) {
      _lastPausedAt = DateTime.now();
      return;
    }
    if (state != AppLifecycleState.resumed || !mounted) return;
    final pausedFor = _lastPausedAt == null
        ? Duration.zero
        : DateTime.now().difference(_lastPausedAt!);
    if (pausedFor < const Duration(seconds: 30)) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      ref.invalidate(pendingUsersProvider);
      ref.invalidate(currentAcademicYearProvider);
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> _refreshDashboard() async {
    // Re-fetch the setup inputs and derived status so the workflow road
    // reflects any task just completed on another screen (or by another admin).
    ref.invalidate(pendingUsersProvider);
    ref.invalidate(currentAcademicYearProvider);
    ref.invalidate(timetableConfigProvider);
    ref.invalidate(feeStructuresProvider(null));
    ref.invalidate(paymentInfoProvider);
    ref.invalidate(adminSetupStatusProvider);
    reloadFailed(ref, [currentSchoolProvider]); // the header logo
    await ref.read(pendingUsersProvider.future).catchError((_) => <UserModel>[]);
  }

  /// The normal dashboard body — pending-approval banner (when any) plus the
  /// feature-tile grid. Only shown once school setup is complete.
  List<Widget> _dashboardBodySlivers(
      BuildContext context, int pendingCount, List<_DashCard> cards) {
    return [
      if (pendingCount > 0)
        SliverToBoxAdapter(
          child: Container(
            margin: const EdgeInsets.fromLTRB(16, 16, 16, 0),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              // On white, like the cards: a translucent tint over the
              // grey-blue page came out a drab grey.
              color: Color.alphaBlend(AppColors.warning.withValues(alpha: 0.1),
                  AppColors.cardBackground),
              border: Border.all(color: AppColors.warning),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Row(
              children: [
                const Icon(Icons.warning_amber, color: AppColors.warning),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    pendingCount == 1
                        ? '1 user awaiting approval.'
                        : '$pendingCount users awaiting approval.',
                    style: const TextStyle(
                        color: AppColors.warning,
                        fontWeight: FontWeight.bold),
                  ),
                ),
                TextButton(
                  onPressed: () =>
                      context.go('${RouteNames.adminDashboard}/users'),
                  child: const Text('Review'),
                ),
              ],
            ),
          ),
        ),
      SliverPadding(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
        sliver: SliverGrid(
          delegate: SliverChildBuilderDelegate(
            (ctx, i) => _DashboardCard(card: cards[i]),
            childCount: cards.length,
          ),
          gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
            // Two across on a phone, three on a tablet or the web.
            maxCrossAxisExtent: 240,
            mainAxisSpacing: 14,
            crossAxisSpacing: 14,
            childAspectRatio: 1.1,
          ),
        ),
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authProvider);
    final setupAsync = ref.watch(adminSetupStatusProvider);
    final pendingAsync = ref.watch(pendingUsersProvider);
    final currentYearAsync = ref.watch(currentAcademicYearProvider);
    final topPadding = MediaQuery.of(context).padding.top;

    final int pendingCount = pendingAsync.when(
      data: (users) => users.length,
      loading: () => 0,
      error: (_, __) => 0,
    );
    final String? currentYear =
        currentYearAsync.valueOrNull?['year_label'] as String?;

    final double avatarRadius = R.fluid(context, 46, min: 36, max: 54);
    const double cardRadius = 24.0;
    const double cardHMargin = 16.0;
    final double cardIntoNavy = R.fluid(context, 56, min: 44, max: 64);
    final screenW = MediaQuery.sizeOf(context).width;
    final nameStyle = GoogleFonts.poppins(
        fontSize: 20, fontWeight: FontWeight.w800,
        color: Colors.white, height: 1.1, letterSpacing: 1);
    final nameMaxLines = screenW < 360 ? 1 : 2;
    // A school name that wraps to two lines ran under the avatar on 375 pt
    // phones (iPhone SE: "Public School" hidden). Measure it and drop the
    // navy band, and the card with it, by however much the name needs.
    // Row width left for the name: 22 + 6 side insets, 40 logo, 10 gap,
    // three 48 px icon buttons.
    final namePainter = TextPainter(
      text: TextSpan(text: auth.schoolName ?? 'MIND FORGE', style: nameStyle),
      maxLines: nameMaxLines,
      textDirection: TextDirection.ltr,
      textScaler: MediaQuery.textScalerOf(context),
    )..layout(maxWidth: (screenW - 22 - 6 - 40 - 10 - 3 * 48).clamp(0.0, double.infinity));
    final nameH = namePainter.height;
    namePainter.dispose();
    const double navRowH = 48; // the IconButtons set the row's height
    final nameBottom = 14 + (nameH > navRowH ? nameH : (navRowH + nameH) / 2);
    final baseNavy = R.fluid(context, 108, min: 90, max: 128);
    final nameOverrun = nameBottom + 6 - (baseNavy - cardIntoNavy);
    final double navyH =
        topPadding + baseNavy + (nameOverrun > 0 ? nameOverrun : 0);
    final double cardInternalH = currentYear != null ? R.fluid(context, 155, min: 130, max: 175) : R.fluid(context, 130, min: 110, max: 150);
    final double headerH = navyH + cardInternalH - cardIntoNavy + avatarRadius;

    final cards = [
            _DashCard(icon: Icons.account_balance_wallet_outlined, label: 'Fees',
          subtitle: 'Payment records', color: AppColors.accent,
          route: '${RouteNames.adminDashboard}/fees', badge: 0),
            _DashCard(icon: Icons.calendar_month_outlined, label: 'Timetable',
          subtitle: 'Manage schedule', color: AppColors.primary,
          route: '${RouteNames.adminDashboard}/timetable', badge: 0),
      _DashCard(icon: Icons.people_outlined, label: 'Users',
          subtitle: 'Manage accounts', color: AppColors.secondary,
          route: '${RouteNames.adminDashboard}/users', badge: pendingCount),
      _DashCard(icon: Icons.school_outlined, label: 'Teachers',
          subtitle: 'Photo & description', color: AppColors.primary,
          route: '${RouteNames.adminDashboard}/teachers', badge: 0),
      const _DashCard(icon: Icons.auto_awesome_outlined, label: 'New Year',
          subtitle: 'Academic year', color: AppColors.error,
          route: '${RouteNames.adminDashboard}/academic-year', badge: 0),
      _DashCard(icon: Icons.feedback_outlined, label: 'Feedback',
          subtitle: 'User reports', color: AppColors.primary,
          route: '${RouteNames.adminDashboard}/feedback', badge: 0),
      _DashCard(icon: Icons.campaign_outlined, label: 'Broadcasts',
          subtitle: 'Review & delete', color: AppColors.accent,
          route: '${RouteNames.adminDashboard}/broadcasts', badge: 0),
      _DashCard(icon: Icons.slideshow_outlined, label: 'Presentations',
          subtitle: 'Kept every year', color: AppColors.secondary,
          route: '${RouteNames.adminDashboard}/presentations', badge: 0),
    ];

    return AdminScaffold(
      backgroundColor: AppColors.background,
      body: RefreshIndicator(
        onRefresh: _refreshDashboard,
        child: CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
          // ── Header ───────────────────────────────────────────────────
          SliverToBoxAdapter(
            // Grows with the card (long names, many chips, larger text) so the
            // card never covers the section below; headerH is the usual height.
            child: ConstrainedBox(
              constraints: BoxConstraints(minHeight: headerH),
              child: Stack(
                clipBehavior: Clip.none,
                children: [
                  // Navy curved background
                  Positioned(
                    top: 0, left: 0, right: 0,
                    child: Container(
                      height: navyH,
                      decoration:       BoxDecoration(
                        color: AppColors.primary,
                        borderRadius: const BorderRadius.only(
                          bottomLeft: Radius.circular(44),
                          bottomRight: Radius.circular(44),
                        ),
                      ),
                    ),
                  ),

                  // Top nav row
                  Positioned(
                    top: topPadding + 14,
                    left: 22,
                    right: 6,
                    child: Row(
                      children: [
                        Container(
                          height: 40,
                          width: 40,
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(8),
                          ),
                          padding: const EdgeInsets.all(4),
                          child: SchoolLogo(fit: BoxFit.contain),
                        ),
                        const SizedBox(width: 10),
                        // Expanded, not Flexible + Spacer: those split the
                        // free space in half, and on a 320 px phone the name
                        // got so little that "Hansel" broke as "Han / se…".
                        // Below 360 px a second line runs under the avatar.
                        Expanded(
                          child: Text(
                            auth.schoolName ?? 'MIND FORGE',
                            maxLines: nameMaxLines,
                            overflow: TextOverflow.ellipsis,
                            style: nameStyle),
                        ),
                        IconButton(
                          icon: const Icon(Icons.bug_report_outlined,
                              color: Colors.white, size: 24),
                          tooltip: 'Report a problem',
                          onPressed: () => showReportProblemDialog(context, ref),
                        ),
                        IconButton(
                          tooltip: 'My profile',
                          icon: const Icon(Icons.person_outline_rounded,
                              color: Colors.white, size: 26),
                          onPressed: () =>
                              context.go('${RouteNames.adminDashboard}/profile'),
                        ),
                        IconButton(
                          tooltip: 'Log out',
                          icon: const Icon(Icons.logout,
                              color: Colors.white, size: 24),
                          onPressed: () => confirmLogout(context, ref),
                        ),
                      ],
                    ),
                  ),

                  // White profile card
                  Padding(
                    padding: EdgeInsets.fromLTRB(
                        cardHMargin, navyH - cardIntoNavy, cardHMargin, 12),
                    child: Stack(
                      clipBehavior: Clip.none,
                      alignment: Alignment.topCenter,
                      children: [
                        Container(
                          width: double.infinity,
                          margin: EdgeInsets.only(top: avatarRadius),
                          padding: EdgeInsets.fromLTRB(
                              20, avatarRadius + 14, 20, 20),
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(cardRadius),
                            boxShadow: [
                              BoxShadow(
                                color: Colors.black.withValues(alpha: 0.08),
                                blurRadius: 24,
                                offset: const Offset(0, 8),
                              ),
                            ],
                          ),
                          child: Column(
                            children: [
                              Text(
                                'Welcome back, ${auth.username ?? 'Admin'}',
                                style: GoogleFonts.poppins(
                                    fontSize: R.fs(context, 18, min: 15, max: 22), fontWeight: FontWeight.w700,
                                    color: AppColors.primary),
                                textAlign: TextAlign.center,
                              ),
                              const SizedBox(height: 8),
                              Wrap(
                                spacing: 8,
                                alignment: WrapAlignment.center,
                                children: [
                                  const _Badge(label: 'ADMIN'),
                                  if (currentYear != null)
                                    _Badge(
                                        label: currentYear,
                                        color: AppColors.success),
                                ],
                              ),
                            ],
                          ),
                        ),
                        Positioned(
                          top: 0,
                          child: _ProfileAvatar(
                            username: auth.username ?? 'A',
                            photoUrl: auth.profilePicUrl,
                            radius: avatarRadius,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),

          // ── Setup workflow gate ───────────────────────────────────────
          // Until all four one-time setup tasks are done, the dashboard shows
          // only the setup road. Once complete, the road stays pinned at the
          // top and the normal tiles (Users/approvals, etc.) unlock below.
          ...setupAsync.when(
            loading: () => const [
              SliverToBoxAdapter(
                child: Padding(
                  padding: EdgeInsets.symmetric(vertical: 56),
                  child: Center(child: CircularProgressIndicator()),
                ),
              ),
            ],
            // A transient status error must not lock the admin out — fall back
            // to the full dashboard.
            // Say so, though: the setup road, year badge and approvals
            // banner silently vanished, which read as lost setup.
            error: (_, __) => [
              SliverToBoxAdapter(
                  child: _LoadFailedNotice(onRetry: _refreshDashboard)),
              ..._dashboardBodySlivers(context, pendingCount, cards),
            ],
            data: (status) {
              if (!status.allComplete) {
                return [
                  SliverToBoxAdapter(child: SetupRoadCard(status: status)),
                ];
              }
              return [
                SliverToBoxAdapter(child: SetupRoadCard(status: status)),
                ..._dashboardBodySlivers(context, pendingCount, cards),
              ];
            },
          ),
        ],
        ),
      ),
    );
  }
}

// ─── Shared Widgets ───────────────────────────────────────────────────────────

/// Shown when the school's setup status couldn't be loaded (server
/// unreachable), so the admin knows the missing sections are a load failure.
class _LoadFailedNotice extends StatelessWidget {
  final Future<void> Function() onRetry;
  const _LoadFailedNotice({required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.fromLTRB(16, 16, 16, 0),
      padding: const EdgeInsets.fromLTRB(12, 6, 6, 6),
      decoration: BoxDecoration(
        color: AppColors.error.withValues(alpha: 0.08),
        border: Border.all(color: AppColors.error.withValues(alpha: 0.4)),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        children: [
          const Icon(Icons.cloud_off_outlined, color: AppColors.error),
          const SizedBox(width: 8),
          const Expanded(
            child: Text(
              "Can't reach MindForge, so school setup and approvals aren't shown.",
              style: TextStyle(color: AppColors.textPrimary, fontSize: 13),
            ),
          ),
          TextButton(onPressed: onRetry, child: const Text('Retry')),
        ],
      ),
    );
  }
}

class _ProfileAvatar extends StatelessWidget {
  final String username;
  final String? photoUrl;
  final double radius;
  const _ProfileAvatar({required this.username, this.photoUrl, required this.radius});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: radius * 2,
      height: radius * 2,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: Colors.white,
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.12),
            blurRadius: 16,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: ClipOval(
        child: Builder(
          builder: (_) {
            final fallback = Container(
              color: AppColors.iconContainer,
              child: Center(
                child: Text(
                  username.isNotEmpty ? username[0].toUpperCase() : 'A',
                  style: GoogleFonts.poppins(
                    fontSize: radius * 0.75,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primary,
                  ),
                ),
              ),
            );
            return photoUrl != null
                ? CachedNetworkImage(
                    imageUrl: photoUrl!,
                    fit: BoxFit.cover,
                    errorWidget: (_, __, ___) => fallback,
                  )
                : fallback;
          },
        ),
      ),
    );
  }
}

class _Badge extends StatelessWidget {
  final String label;
  final Color? color;
  const _Badge({required this.label, this.color});

  @override
  Widget build(BuildContext context) {
    final c = color ?? AppColors.primary;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      decoration: BoxDecoration(
        color: c.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        label,
        style: GoogleFonts.poppins(
            fontSize: 12, fontWeight: FontWeight.w600, color: c),
      ),
    );
  }
}

// ─── Dash Card Model ──────────────────────────────────────────────────────────

class _DashCard {
  final IconData icon;
  final String label;
  final String subtitle;
  final Color color;
  final String route;
  final int badge;
  const _DashCard({required this.icon, required this.label,
      required this.subtitle, required this.color, required this.route,
      this.badge = 0});
}

// ─── Dashboard Card ───────────────────────────────────────────────────────────

class _DashboardCard extends StatelessWidget {
  final _DashCard card;
  const _DashboardCard({required this.card});

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: () => context.go(card.route),
      child: Container(
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: AppColors.cardBackground,
          borderRadius: BorderRadius.circular(20),
          boxShadow: [
            BoxShadow(
              color: card.color.withValues(alpha: 0.14),
              blurRadius: 18,
              offset: const Offset(0, 6),
            ),
          ],
        ),
        child: Stack(
          children: [
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: card.color.withValues(alpha: 0.12),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Icon(card.icon, size: 24, color: card.color),
                    ),
                    Icon(Icons.arrow_forward_rounded,
                        size: 16, color: card.color.withValues(alpha: 0.45)),
                  ],
                ),
                const Spacer(),
                Text(card.label,
                    style: const TextStyle(
                        fontSize: 15, fontWeight: FontWeight.w700,
                        color: AppColors.textPrimary)),
                const SizedBox(height: 3),
                Text(card.subtitle,
                    style: const TextStyle(
                        fontSize: 11, color: AppColors.textMuted)),
              ],
            ),
            if (card.badge > 0)
              Positioned(
                top: 0,
                right: 0,
                child: Container(
                  padding: const EdgeInsets.all(6),
                  decoration: const BoxDecoration(
                      color: AppColors.error, shape: BoxShape.circle),
                  child: Text('${card.badge}',
                      style: const TextStyle(
                          color: Colors.white, fontSize: 11,
                          fontWeight: FontWeight.bold)),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
