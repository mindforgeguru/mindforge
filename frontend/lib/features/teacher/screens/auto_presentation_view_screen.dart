import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:intl/intl.dart';
import 'package:share_plus/share_plus.dart';

import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/widgets/error_view.dart';
import '../../auth/providers/auth_provider.dart';
import '../providers/presentation_provider.dart';
import '../widgets/teacher_scaffold.dart';
import '../../../core/utils/api_error.dart';
import 'package:mindforge/core/utils/text_limit.dart';
import '../../../core/widgets/hold_to_confirm_button.dart';

// ── Grade colour palette ─────────────────────────────────────────────────────
// Same hues the dashboard's Today's Workflow card uses for grade pills, so
// the presentation viewer feels like part of the same colour-coded system.

const _grade8Color = Color(0xFF3B82F6); // blue
const _grade9Color = Color(0xFF8B5CF6); // purple
const _grade10Color = Color(0xFFF97316); // orange

Color _gradeColor(int? grade) {
  switch (grade) {
    case 8:
      return _grade8Color;
    case 9:
      return _grade9Color;
    case 10:
      return _grade10Color;
    default:
      return AppColors.primary;
  }
}

/// Slightly lighter variant used as the second stop in gradients.
Color _gradeColorLight(int? grade) =>
    Color.lerp(_gradeColor(grade), Colors.white, 0.25)!;

String _subjectEmoji(String? subject) {
  final s = (subject ?? '').toLowerCase();
  if (s.contains('phys')) return '⚛️';
  if (s.contains('chem')) return '🧪';
  if (s.contains('bio')) return '🌿';
  if (s.contains('math')) return '🔢';
  if (s.contains('hist') || s.contains('civic')) return '🏛️';
  if (s.contains('geo')) return '🌍';
  if (s.contains('eco')) return '💹';
  if (s.contains('comp') || s.contains('ai')) return '💻';
  if (s.contains('eng')) return '📖';
  if (s.contains('env')) return '🌱';
  return '📚';
}

const _pptxType =
    'application/vnd.openxmlformats-officedocument.presentationml.presentation';

class AutoPresentationViewScreen extends ConsumerStatefulWidget {
  final int presentationId;
  const AutoPresentationViewScreen({super.key, required this.presentationId});

  @override
  ConsumerState<AutoPresentationViewScreen> createState() =>
      _AutoPresentationViewScreenState();
}

class _AutoPresentationViewScreenState
    extends ConsumerState<AutoPresentationViewScreen> {
  late final PageController _pageCtrl = PageController();
  int _viewerIndex = 0;
  Timer? _processingPoll;

  @override
  void dispose() {
    _processingPoll?.cancel();
    _pageCtrl.dispose();
    super.dispose();
  }

  void _startProcessingPoll() {
    _processingPoll?.cancel();
    _processingPoll = Timer.periodic(const Duration(seconds: 4), (_) {
      ref.invalidate(presentationDetailProvider(widget.presentationId));
    });
  }

  void _stopProcessingPoll() {
    _processingPoll?.cancel();
    _processingPoll = null;
  }

  /// Delete this presentation (only a failed one of the teacher's own) and return
  /// to the dashboard list. Used to clear out a deck whose generation failed.
  Future<void> _deletePresentation(String? chapter) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete presentation?'),
        content: Text(
          '"${chapter ?? 'This presentation'}" will be permanently deleted.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          HoldToConfirmButton(
            label: 'Delete',
            onConfirmed: () => Navigator.pop(ctx, true),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    _stopProcessingPoll();
    try {
      await ref.read(apiClientProvider).deletePresentation(widget.presentationId);
      try { ref.invalidate(presentationListProvider); } catch (_) {}
      try { ref.invalidate(presentationLibraryProvider); } catch (_) {}
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Deleted "${chapter ?? 'presentation'}".')),
      );
      context.go('${RouteNames.teacherDashboard}/presentations');
    } on DioException catch (e) {
      final body = e.response?.data;
      final msg = body is Map && body['detail'] is String
          ? body['detail'] as String
          : apiErrorMessage(e);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(msg), backgroundColor: AppColors.error),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Delete failed: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error),
      );
    }
  }

  bool _downloadingPptx = false;

  /// The deck as a PowerPoint in the slides skill's look, each box flying in
  /// on a click; shared (or, on the web, downloaded) under the server's name.
  Future<void> _downloadPptx(BuildContext btnContext) async {
    final box = btnContext.findRenderObject() as RenderBox?;
    final origin =
        box == null ? null : box.localToGlobal(Offset.zero) & box.size;
    setState(() => _downloadingPptx = true);
    try {
      final file = await ref
          .read(apiClientProvider)
          .downloadPresentationPptx(widget.presentationId);
      final name = file.fileName ?? 'presentation.pptx';
      await SharePlus.instance.share(ShareParams(
        files: [
          XFile.fromData(Uint8List.fromList(file.bytes),
              mimeType: _pptxType, name: name),
        ],
        fileNameOverrides: [name],
        sharePositionOrigin: origin,
      ));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Download failed: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _downloadingPptx = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final detailAsync =
        ref.watch(presentationDetailProvider(widget.presentationId));

    return TeacherScaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Text(
          'Auto Presentation',
          style: GoogleFonts.poppins(
            fontSize: 16, fontWeight: FontWeight.w700, color: Colors.white,
          ),
        ),
        backgroundColor: AppColors.primary,
        actions: [
          if (detailAsync.valueOrNull?['status'] == 'READY')
            _downloadingPptx
                ? const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 14),
                    child: SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                            strokeWidth: 2, color: Colors.white)),
                  )
                : Builder(
                    builder: (btnContext) => IconButton(
                      tooltip: 'Download as PowerPoint',
                      icon: const Icon(Icons.download_outlined),
                      onPressed: () => _downloadPptx(btnContext),
                    ),
                  ),
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh),
            onPressed: () => ref.invalidate(
                presentationDetailProvider(widget.presentationId)),
          ),
        ],
      ),
      body: detailAsync.when(
        loading: () =>
            const Center(child: CircularProgressIndicator()),
        error: (e, _) => ErrorView(
          error: e,
          onRetry: () => ref.invalidate(
              presentationDetailProvider(widget.presentationId)),
        ),
        data: (data) {
          final status = data['status'] as String? ?? 'PROCESSING';
          if (status == 'PROCESSING') {
            _startProcessingPoll();
            return _ProcessingView(chapter: data['chapter_name']?.toString());
          }
          _stopProcessingPoll();
          if (status == 'FAILED') {
            return _FailedView(
              reason: data['failure_reason']?.toString(),
              onRetry: () => ref.invalidate(
                  presentationDetailProvider(widget.presentationId)),
              onDelete: data['can_delete'] == true
                  ? () => _deletePresentation(data['chapter_name']?.toString())
                  : null,
            );
          }
          return RefreshIndicator(
            onRefresh: () async => ref.invalidate(
                presentationDetailProvider(widget.presentationId)),
            child: _ReadyView(
              data: data,
              pageCtrl: _pageCtrl,
              viewerIndex: _viewerIndex,
              onPage: (i) => setState(() => _viewerIndex = i),
            ),
          );
        },
      ),
    );
  }
}

class _ProcessingView extends StatelessWidget {
  final String? chapter;
  const _ProcessingView({this.chapter});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const CircularProgressIndicator(),
            const SizedBox(height: 18),
            Text(
              'AI is generating slides for ${chapter ?? "this chapter"}…',
              textAlign: TextAlign.center,
              style: GoogleFonts.poppins(
                fontSize: 13, fontWeight: FontWeight.w600,
                color: AppColors.textSecondary,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Usually finishes in 30-90 seconds. This page will refresh automatically.',
              textAlign: TextAlign.center,
              style: GoogleFonts.poppins(
                fontSize: 11, color: AppColors.textMuted,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _FailedView extends StatelessWidget {
  final String? reason;
  final VoidCallback onRetry;
  final VoidCallback? onDelete;
  const _FailedView({
    required this.reason,
    required this.onRetry,
    required this.onDelete,
  });

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.error_outline, color: AppColors.error, size: 40),
            const SizedBox(height: 14),
            Text(
              'Generation failed.',
              style: GoogleFonts.poppins(
                fontSize: 14, fontWeight: FontWeight.w700,
                color: AppColors.error,
              ),
            ),
            if (reason != null && reason!.isNotEmpty) ...[
              const SizedBox(height: 6),
              Text(
                reason!,
                textAlign: TextAlign.center,
                style: GoogleFonts.poppins(
                  fontSize: 11, color: AppColors.textMuted,
                ),
              ),
            ],
            const SizedBox(height: 14),
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                OutlinedButton.icon(
                  icon: const Icon(Icons.refresh),
                  label: const Text('Refresh'),
                  onPressed: onRetry,
                ),
                if (onDelete != null) const SizedBox(width: 10),
                if (onDelete != null) OutlinedButton.icon(
                  icon: const Icon(Icons.delete_outline),
                  label: const Text('Delete'),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppColors.error,
                    side: const BorderSide(color: AppColors.error),
                  ),
                  onPressed: onDelete,
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _ReadyView extends ConsumerWidget {
  final Map<String, dynamic> data;
  final PageController pageCtrl;
  final int viewerIndex;
  final ValueChanged<int> onPage;

  const _ReadyView({
    required this.data,
    required this.pageCtrl,
    required this.viewerIndex,
    required this.onPage,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final slides = (data['slides'] as List<dynamic>? ?? <dynamic>[])
        .cast<Map<String, dynamic>>();
    final total = data['total_slides'] as int? ?? slides.length;
    final myAdopted = data['my_adopted'] as bool? ?? false;
    final myCurrent = data['my_current_slide_index'] as int? ?? 0;
    final myPeriods = data['my_periods_used'] as int? ?? 0;
    final recPeriods = data['recommended_periods'] as int? ?? 0;
    final defaultPerPeriod = data['default_slides_per_period'] as int? ?? 0;
    final slidesLeft = data['my_slides_left'] as int? ?? 0;
    final periodsLeft = data['my_periods_left'] as int? ?? 0;
    final perPeriodSuggested =
        data['my_slides_per_period_suggested'] as int? ?? defaultPerPeriod;

    final progressPct =
        total > 0 ? (myCurrent / total).clamp(0.0, 1.0) : 0.0;
    final presentationId = data['id'] as int;
    final grade = data['grade'] as int?;
    final subject = data['subject']?.toString();
    final gColor = _gradeColor(grade);
    final gColorLight = _gradeColorLight(grade);
    final emoji = _subjectEmoji(subject);

    // Give the slide a generous, screen-proportional height and let the WHOLE
    // page scroll, so a full slide is visible instead of being squeezed into
    // whatever space is left between the banner, progress card and the
    // period-logs strip.
    final slideViewerHeight =
        (MediaQuery.of(context).size.height * 0.72).clamp(420.0, 760.0);

    return SingleChildScrollView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 12),
      child: Column(
        children: [
          // ── Plan summary banner ────────────────────────────────────────
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            decoration: BoxDecoration(
              gradient: LinearGradient(
                colors: [gColor, gColorLight],
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
              ),
              borderRadius: BorderRadius.circular(14),
              boxShadow: [
                BoxShadow(
                  color: gColor.withValues(alpha: 0.25),
                  blurRadius: 10,
                  offset: const Offset(0, 4),
                ),
              ],
            ),
            child: Row(
              children: [
                Text(emoji, style: const TextStyle(fontSize: 26)),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${data['chapter_name']}',
                        style: GoogleFonts.poppins(
                          fontSize: 15, fontWeight: FontWeight.w800,
                          color: Colors.white,
                        ),
                      ),
                      Text(
                        'Grade ${data['grade']} · ${data['subject']}',
                        style: GoogleFonts.poppins(
                          fontSize: 11,
                          color: Colors.white.withValues(alpha: 0.85),
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Row(
                        children: [
                          _BannerStat(
                            icon: '⏱️',
                            label: '$recPeriods ${recPeriods == 1 ? 'period' : 'periods'}',
                          ),
                          const SizedBox(width: 6),
                          _BannerStat(
                            icon: '🎯',
                            label: '$defaultPerPeriod / period',
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          // ── Progress card OR adopt prompt ───────────────────────────────
          // Uniform border + ClipRRect + inner 4-px stripe avoid Flutter's
          // "non-uniform Border + BorderRadius silently drops children"
          // bug (which left this box blank on Flutter web).
          Container(
            decoration: BoxDecoration(
              color: AppColors.cardBackground,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: gColor.withValues(alpha: 0.18)),
            ),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(11),
              child: IntrinsicHeight(
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Container(width: 4, color: gColor),
                    Expanded(
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(14, 10, 14, 12),
                        child: myAdopted
                ? Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Text('📈',
                              style: TextStyle(fontSize: 14)),
                          const SizedBox(width: 6),
                          Text(
                            'YOUR PROGRESS',
                            style: GoogleFonts.poppins(
                              fontSize: 11, fontWeight: FontWeight.w800,
                              color: gColor,
                              letterSpacing: 1.4,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      ClipRRect(
                        borderRadius: BorderRadius.circular(4),
                        child: LinearProgressIndicator(
                          value: progressPct,
                          minHeight: 10,
                          backgroundColor: gColor.withValues(alpha: 0.12),
                          valueColor: AlwaysStoppedAnimation(gColor),
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '$myCurrent / $total slides   ·   $myPeriods / $recPeriods periods used',
                        style: GoogleFonts.poppins(
                          fontSize: 12, color: AppColors.textPrimary,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      if (slidesLeft > 0) ...[
                        const SizedBox(height: 2),
                        Text(
                          '$periodsLeft ${periodsLeft == 1 ? 'period' : 'periods'} left · aim for ~$perPeriodSuggested ${perPeriodSuggested == 1 ? 'slide' : 'slides'} next period',
                          style: GoogleFonts.poppins(
                            fontSize: 11, color: AppColors.textMuted,
                          ),
                        ),
                      ],
                      const SizedBox(height: 10),
                      FilledButton.icon(
                        onPressed: () => _showPeriodLogDialog(
                          context, ref, data, viewerIndex,
                        ),
                        icon: const Icon(Icons.check_circle_outline,
                            size: 16),
                        label: Text(
                          'Log this period',
                          style: GoogleFonts.poppins(
                              fontSize: 12, fontWeight: FontWeight.w700),
                        ),
                        style: FilledButton.styleFrom(
                          backgroundColor: gColor,
                          foregroundColor: Colors.white,
                          minimumSize: const Size(double.infinity, 42),
                        ),
                      ),
                      const SizedBox(height: 2),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: TextButton.icon(
                          onPressed: () => _unadoptThisDeck(
                            context, ref, presentationId,
                          ),
                          icon: const Icon(Icons.remove_circle_outline,
                              size: 15),
                          label: Text(
                            'Remove from my dashboard',
                            style: GoogleFonts.poppins(
                                fontSize: 11, fontWeight: FontWeight.w600),
                          ),
                          style: TextButton.styleFrom(
                            foregroundColor: AppColors.error,
                            padding: const EdgeInsets.symmetric(
                                horizontal: 4, vertical: 0),
                            minimumSize: const Size(0, 32),
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                          ),
                        ),
                      ),
                    ],
                  )
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Text('🪧',
                              style: TextStyle(fontSize: 14)),
                          const SizedBox(width: 6),
                          Text(
                            'NOT ON YOUR DASHBOARD',
                            style: GoogleFonts.poppins(
                              fontSize: 11, fontWeight: FontWeight.w800,
                              color: gColor,
                              letterSpacing: 1.4,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'You can browse this deck without adopting it. '
                        'Adopt it for your class to track progress and log '
                        'periods.',
                        style: GoogleFonts.poppins(
                          fontSize: 12, color: AppColors.textPrimary,
                          height: 1.3,
                        ),
                      ),
                      const SizedBox(height: 10),
                      FilledButton.icon(
                        onPressed: () => _adoptThisDeck(context, ref, presentationId),
                        icon: const Icon(Icons.add_to_photos_outlined,
                            size: 16),
                        label: Text(
                          'Adopt for my class',
                          style: GoogleFonts.poppins(
                              fontSize: 12, fontWeight: FontWeight.w700),
                        ),
                        style: FilledButton.styleFrom(
                          backgroundColor: gColor,
                          foregroundColor: Colors.white,
                          minimumSize: const Size(double.infinity, 42),
                        ),
                      ),
                    ],
                  ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 10),
          // ── Slide viewer ───────────────────────────────────────────────
          SizedBox(
            height: slideViewerHeight,
            child: slides.isEmpty
                ? Center(
                    child: Text(
                      'No slides yet.',
                      style: GoogleFonts.poppins(
                          color: AppColors.textMuted, fontSize: 12),
                    ),
                  )
                : _SlideViewer(
                    slides: slides,
                    pageCtrl: pageCtrl,
                    viewerIndex: viewerIndex,
                    onPage: onPage,
                    accentColor: gColor,
                    label: [
                      data['subject']?.toString() ?? '',
                      if (data['grade'] != null) 'Grade ${data['grade']}',
                      data['chapter_name']?.toString() ?? '',
                    ].where((x) => x.isNotEmpty).join(' · '),
                    onEditSlide: (slide) => _showEditSlideDialog(
                      context, ref, data['id'] as int, slide,
                    ),
                  ),
          ),
          // ── Period logs at the bottom ──────────────────────────────────
          const SizedBox(height: 8),
          _PeriodLogsStrip(
            logs: (data['period_logs'] as List<dynamic>? ?? <dynamic>[])
                .cast<Map<String, dynamic>>(),
            currentTeacherId: ref.watch(authProvider).userId,
            onEdit: (log) => _showEditPeriodLogDialog(
              context, ref, presentationId, log, total,
            ),
          ),
        ],
      ),
    );
  }
}

class _BannerStat extends StatelessWidget {
  final String icon;
  final String label;
  const _BannerStat({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.22),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(icon, style: const TextStyle(fontSize: 12)),
          const SizedBox(width: 4),
          Text(
            label,
            style: GoogleFonts.poppins(
              fontSize: 10.5, color: Colors.white,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class _SlideViewer extends StatelessWidget {
  final List<Map<String, dynamic>> slides;
  final PageController pageCtrl;
  final int viewerIndex;
  final ValueChanged<int> onPage;
  final void Function(Map<String, dynamic>) onEditSlide;
  final Color accentColor;
  final String label;

  const _SlideViewer({
    required this.slides,
    required this.pageCtrl,
    required this.viewerIndex,
    required this.onPage,
    required this.onEditSlide,
    required this.accentColor,
    this.label = '',
  });

  @override
  Widget build(BuildContext context) {
    final cur = slides[viewerIndex.clamp(0, slides.length - 1)];
    return Column(
      children: [
        Expanded(
          child: PageView.builder(
            controller: pageCtrl,
            itemCount: slides.length,
            onPageChanged: onPage,
            itemBuilder: (_, i) => _SlideCard(
              index: i,
              total: slides.length,
              slide: slides[i],
              label: label,
            ),
          ),
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            IconButton(
              tooltip: 'Previous slide',
              icon: const Icon(Icons.chevron_left),
              onPressed: viewerIndex == 0
                  ? null
                  : () => pageCtrl.previousPage(
                        duration: const Duration(milliseconds: 200),
                        curve: Curves.easeOut,
                      ),
            ),
            Expanded(
              child: Text(
                'Slide ${viewerIndex + 1} of ${slides.length}',
                textAlign: TextAlign.center,
                style: GoogleFonts.poppins(
                  fontSize: 12, color: AppColors.textSecondary,
                ),
              ),
            ),
            IconButton(
              icon: const Icon(Icons.edit_outlined, size: 18),
              tooltip: 'Edit slide',
              onPressed: () => onEditSlide(cur),
            ),
            IconButton(
              tooltip: 'Next slide',
              icon: const Icon(Icons.chevron_right),
              onPressed: viewerIndex >= slides.length - 1
                  ? null
                  : () => pageCtrl.nextPage(
                        duration: const Duration(milliseconds: 200),
                        curve: Curves.easeOut,
                      ),
            ),
          ],
        ),
        Center(
          child: TextButton.icon(
            icon: const Icon(Icons.fullscreen, size: 18),
            label: Text(
              'View fullscreen',
              style: GoogleFonts.poppins(
                fontSize: 12, fontWeight: FontWeight.w600,
              ),
            ),
            style: TextButton.styleFrom(foregroundColor: accentColor),
            onPressed: () => Navigator.of(context).push(
              PageRouteBuilder(
                opaque: true,
                barrierColor: Colors.black,
                fullscreenDialog: true,
                transitionDuration: const Duration(milliseconds: 180),
                pageBuilder: (_, __, ___) => FullscreenSlideOverlay(
                  slides: slides,
                  initialIndex: viewerIndex,
                  accentColor: accentColor,
                  label: label,
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

// ── Fullscreen overlay ───────────────────────────────────────────────────────
//
// Modal route that fills the whole viewport with a single slide at a time.
// Reuses _SlideCard so the look is identical to the inline viewer, just
// scaled up to the available width/height. Prev/next arrows + a close X
// in the corner. Keyboard ←/→/Esc also navigate / dismiss.

/// Public for the Present-mode widget test only.
@visibleForTesting
class FullscreenSlideOverlay extends StatefulWidget {
  final List<Map<String, dynamic>> slides;
  final int initialIndex;
  final Color accentColor;

  /// "Mathematics · Grade 8 · Cubes and Cube Roots", above each title.
  final String label;

  const FullscreenSlideOverlay({
    super.key,
    required this.slides,
    required this.initialIndex,
    required this.accentColor,
    this.label = '',
  });

  @override
  State<FullscreenSlideOverlay> createState() =>
      _FullscreenSlideOverlayState();
}

class _FullscreenSlideOverlayState extends State<FullscreenSlideOverlay> {
  late PageController _ctrl;
  late int _idx;
  final FocusNode _focus = FocusNode();
  // Present mode (the slides skill's Fly In): boxes showing on each slide.
  // Each click reveals the next box; the label and title already show, and
  // the cover and closing slides show everything at once.
  final Map<int, int> _shown = {};
  // Speaker notes stay off the projected slide unless the teacher shows them.
  bool _notes = false;

  // What the pages show: each slide, or a crowded one in "(continued)"
  // parts; _of[page] is the deck's own slide number for the counter.
  late final List<Map<String, dynamic>> _pages;
  late final List<int> _of;

  int _boxes(int i) =>
      _slideBlocks(_pages[i]['body_md']?.toString() ?? '').length;

  bool _animated(int i) => i != 0 && i != _pages.length - 1;

  int _revealOf(int i) => _animated(i) ? (_shown[i] ?? 0) : _boxes(i);

  @override
  void initState() {
    super.initState();
    final last = widget.slides.length - 1;
    _pages = [];
    _of = [];
    var start = 0;
    for (var i = 0; i < widget.slides.length; i++) {
      // The cover and closing slides show everything at once: never split.
      final parts = (i == 0 || i == last)
          ? [widget.slides[i]]
          : _presentPages(widget.slides[i]);
      if (i == widget.initialIndex) start = _pages.length;
      _pages.addAll(parts);
      _of.addAll(List.filled(parts.length, i));
    }
    _idx = start;
    _ctrl = PageController(initialPage: _idx);
  }

  /// → / Space / tap: the next box, or the next slide once all show.
  void _advance() {
    if (_animated(_idx) && _revealOf(_idx) < _boxes(_idx)) {
      setState(() => _shown[_idx] = _revealOf(_idx) + 1);
      return;
    }
    _go(1);
  }

  @override
  void dispose() {
    _ctrl.dispose();
    _focus.dispose();
    super.dispose();
  }

  void _go(int delta) {
    final target = (_idx + delta).clamp(0, _pages.length - 1);
    if (target == _idx) return;
    // Going forward a slide starts with its boxes hidden; going back shows
    // the slide as it was left, complete.
    // The index moves now, not when the page settles: a second press during
    // the 180 ms slide used to act on the old slide and was lost.
    setState(() {
      _shown[target] = delta > 0 ? 0 : _boxes(target);
      _idx = target;
    });
    _ctrl.animateToPage(
      target,
      duration: const Duration(milliseconds: 180),
      curve: Curves.easeOut,
    );
  }

  KeyEventResult _onKey(FocusNode _, KeyEvent e) {
    if (e is! KeyDownEvent) return KeyEventResult.ignored;
    if (e.logicalKey == LogicalKeyboardKey.arrowRight ||
        e.logicalKey == LogicalKeyboardKey.space ||
        e.logicalKey == LogicalKeyboardKey.pageDown) {
      _advance();
      return KeyEventResult.handled;
    }
    if (e.logicalKey == LogicalKeyboardKey.pageUp) {
      _go(-1);
      return KeyEventResult.handled;
    }
    if (e.logicalKey == LogicalKeyboardKey.arrowLeft) {
      _go(-1);
      return KeyEventResult.handled;
    }
    if (e.logicalKey == LogicalKeyboardKey.escape) {
      Navigator.of(context).maybePop();
      return KeyEventResult.handled;
    }
    if (e.logicalKey == LogicalKeyboardKey.keyN) {
      setState(() => _notes = !_notes);
      return KeyEventResult.handled;
    }
    return KeyEventResult.ignored;
  }

  @override
  Widget build(BuildContext context) {
    final total = _pages.length;
    return Scaffold(
      backgroundColor: Colors.black,
      body: SafeArea(
        child: Focus(
          focusNode: _focus,
          autofocus: true,
          onKeyEvent: _onKey,
          child: Stack(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(24, 56, 24, 40),
                child: Column(
                  children: [
                    Expanded(
                      child: PageView.builder(
                        controller: _ctrl,
                        itemCount: total,
                        onPageChanged: (i) => setState(() {
                          // A swipe forward starts the slide hidden, like →.
                          _shown.putIfAbsent(i, () => i > _idx ? 0 : _boxes(i));
                          _idx = i;
                        }),
                        itemBuilder: (_, i) => GestureDetector(
                          behavior: HitTestBehavior.opaque,
                          onTap: _advance,
                          // A 16:9 slide scaled to the screen, like a projector.
                          child: Center(
                            child: AspectRatio(
                              aspectRatio: 16 / 9,
                              child: FittedBox(
                                fit: BoxFit.contain,
                                child: _PresentSlide(
                                  slide: _pages[i],
                                  label: widget.label,
                                  dark: !_animated(i),
                                  reveal: _revealOf(i),
                                ),
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                    // Speaker notes sit under the slide, only when asked for.
                    if (_notes &&
                        (_pages[_idx]['speaker_notes']?.toString() ?? '')
                            .trim()
                            .isNotEmpty)
                      Container(
                        margin: const EdgeInsets.only(top: 10),
                        constraints: const BoxConstraints(maxHeight: 120),
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.08),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: SingleChildScrollView(
                          child: Text(
                            _pages[_idx]['speaker_notes'].toString(),
                            style: _Look.body(13, color: Colors.white70),
                          ),
                        ),
                      ),
                    const SizedBox(height: 24),
                  ],
                ),
              ),
              Positioned(
                top: 12, right: 60,
                child: IconButton(
                  icon: Icon(
                    _notes ? Icons.speaker_notes : Icons.speaker_notes_off,
                    color: Colors.white,
                  ),
                  tooltip: _notes ? 'Hide speaker notes (N)' : 'Show speaker notes (N)',
                  onPressed: () => setState(() => _notes = !_notes),
                ),
              ),
              Positioned(
                top: 12, right: 12,
                child: IconButton(
                  icon: const Icon(Icons.close, color: Colors.white),
                  tooltip: 'Exit fullscreen',
                  onPressed: () => Navigator.of(context).maybePop(),
                ),
              ),
              Positioned(
                left: 0, top: 0, bottom: 0,
                child: Center(
                  child: IconButton(
                    tooltip: 'Previous slide',
                    iconSize: 36,
                    icon: const Icon(Icons.chevron_left, color: Colors.white70),
                    onPressed: _idx == 0 ? null : () => _go(-1),
                  ),
                ),
              ),
              Positioned(
                right: 0, top: 0, bottom: 0,
                child: Center(
                  child: IconButton(
                    tooltip: 'Next slide',
                    iconSize: 36,
                    icon: const Icon(Icons.chevron_right, color: Colors.white70),
                    onPressed: _idx >= total - 1 &&
                            _revealOf(_idx) >= _boxes(_idx)
                        ? null
                        : _advance,
                  ),
                ),
              ),
              Positioned(
                bottom: 16, left: 0, right: 0,
                child: Center(
                  child: Text(
                    'Slide ${_of[_idx] + 1} of ${widget.slides.length}   ·   tap, → or Space for the next box   ·   N for notes   ·   Esc to exit',
                    style: GoogleFonts.poppins(
                      fontSize: 12, color: Colors.white60,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// One box of a slide body: a point, or a fenced code / output block. The
/// presenter reveals boxes one per click (the slides skill's Fly In).
class _SlideBlock {
  /// The words with markdown emphasis removed (what the tests and Edit see).
  final String text;

  /// The line as written, emphasis included, for bold and code runs.
  final String md;
  final bool bullet;
  final String kind; // 'text' | 'answer' | 'code' | 'output' | 'table'

  /// The markdown it came from, so Present mode can move it to a
  /// "(continued)" page.
  final String src;
  const _SlideBlock(this.text,
      {String? md, this.bullet = false, this.kind = 'text', String? src})
      : md = md ?? text,
        src = src ?? text;

  bool get mono => kind == 'code' || kind == 'output' || kind == 'table';

  /// A working ladder or long program: Present mode gives it its own column.
  bool get tall => mono && '\n'.allMatches(text).length >= 5;
}

/// PowerPoint's soft line break and form feed become spaces; other control
/// characters (from imported decks) go.
String _cleanText(String s) => s
    .replaceAll(RegExp(r'[\v\f]'), ' ')
    .replaceAll(RegExp(r'[\x00-\x08\x0e-\x1f\x7f]'), '');

bool _isTableRow(String t) => t.length > 1 && t.startsWith('|') && t.endsWith('|');

/// A markdown table as aligned columns (the skill's compact result table);
/// the |---| rule under the header is dropped. Same as the PowerPoint.
String _tableText(List<String> rows) {
  var cells = [
    for (final r in rows)
      r.substring(1, r.length - 1).split('|').map((c) => c.trim()).toList(),
  ];
  final rule = RegExp(r'^:?-+:?$');
  cells = cells.where((r) => !r.every((c) => c.isEmpty || rule.hasMatch(c))).toList();
  if (cells.isEmpty) return '';
  final n = cells.map((r) => r.length).reduce((a, b) => a > b ? a : b);
  for (final r in cells) {
    while (r.length < n) {
      r.add('');
    }
  }
  final widths = [
    for (var k = 0; k < n; k++)
      cells.map((r) => r[k].length).reduce((a, b) => a > b ? a : b),
  ];
  return cells
      .map((r) => [for (var k = 0; k < n; k++) r[k].padRight(widths[k])]
          .join('   ')
          .trimRight())
      .join('\n');
}

List<_SlideBlock> _slideBlocks(String markdown) {
  final blocks = <_SlideBlock>[];
  final lines = _cleanText(markdown).trim().split('\n');
  var i = 0;
  while (i < lines.length) {
    final line = lines[i].trimRight();
    final t = line.trim();
    if (t.startsWith('```')) {
      final kind = t.substring(3).trim().toLowerCase() == 'output' ? 'output' : 'code';
      final body = <String>[];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        body.add(lines[i].trimRight());
        i++;
      }
      i++; // the closing fence (or the end)
      if (body.any((l) => l.trim().isNotEmpty)) {
        blocks.add(_SlideBlock(body.join('\n'),
            kind: kind,
            src: '```${kind == 'output' ? 'output' : ''}\n${body.join('\n')}\n```'));
      }
      continue;
    }
    if (_isTableRow(t)) {
      final rows = <String>[];
      while (i < lines.length && _isTableRow(lines[i].trim())) {
        rows.add(lines[i].trim());
        i++;
      }
      final table = _tableText(rows);
      if (table.isNotEmpty) {
        blocks.add(_SlideBlock(table, kind: 'table', src: rows.join('\n')));
      }
      continue;
    }
    i++;
    if (t.isEmpty) continue;
    var text = t;
    var bullet = false;
    if (text.startsWith('- ') || text.startsWith('* ')) {
      text = text.substring(2);
      bullet = true;
    } else if (RegExp(r'^\d+[.)]\s').hasMatch(text)) {
      bullet = true;
    } else if (text.startsWith('#')) {
      text = text.replaceAll(RegExp(r'^#+\s*'), '');
    }
    final plain = _plainInline(text);
    final answer = RegExp(r'^answer\b', caseSensitive: false).hasMatch(plain);
    blocks.add(_SlideBlock(plain,
        md: text, bullet: bullet, kind: answer ? 'answer' : 'text', src: t));
  }
  return blocks;
}

final _inlineMd =
    RegExp(r'\*\*(.+?)\*\*|`([^`]+)`|(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])');

/// Markdown emphasis and inline code shown as plain text. (replaceAll with
/// r'$1' inserts a literal "$1" in Dart, so every bold word showed as "$1";
/// and "2 * 3 * 4" isn't italics.)
String _plainInline(String text) =>
    text.replaceAllMapped(_inlineMd, (m) => m[1] ?? m[2] ?? m[3]!);

/// The same line as styled runs: bold, italic and code words keep their look.
List<InlineSpan> _inlineSpans(String md, TextStyle base, double monoSize) {
  final spans = <InlineSpan>[];
  var pos = 0;
  for (final m in _inlineMd.allMatches(md)) {
    if (m.start > pos) spans.add(TextSpan(text: md.substring(pos, m.start)));
    if (m[1] != null) {
      spans.add(TextSpan(text: m[1], style: const TextStyle(fontWeight: FontWeight.w800)));
    } else if (m[2] != null) {
      spans.add(TextSpan(
          text: m[2],
          style: GoogleFonts.jetBrainsMono(fontSize: monoSize, color: base.color)));
    } else {
      spans.add(TextSpan(text: m[3], style: const TextStyle(fontStyle: FontStyle.italic)));
    }
    pos = m.end;
  }
  if (pos < md.length) spans.add(TextSpan(text: md.substring(pos)));
  return spans;
}

// ── The slides skill's look ("fresh classroom look") ────────────────────────
// Rubik headings, Nunito Sans body, JetBrains Mono code; ink on paper, tint
// boxes, blue labels, yellow for the current box and answers, dark code
// boxes, green output. The same as the PowerPoint download (deck_pptx.py).

class _Look {
  static const ink = Color(0xFF1B2A41);
  static const paper = Color(0xFFFBF8F1);
  static const tint = Color(0xFFEAF1FB);
  static const blue = Color(0xFF2F6FDE);
  static const yellow = Color(0xFFF2B134);
  static const codeBg = Color(0xFF1E2738);
  static const codeText = Color(0xFFE6EDF7);
  static const outBg = Color(0xFFE3F2E8);
  static const outText = Color(0xFF154D31);
  static const answerBg = Color(0xFFFDF3DC);

  static TextStyle head(double size, {Color color = ink}) => GoogleFonts.rubik(
      fontSize: size, fontWeight: FontWeight.w700, color: color, height: 1.2);

  static TextStyle body(double size, {Color color = ink, FontWeight? weight}) =>
      GoogleFonts.nunitoSans(
          fontSize: size, color: color, height: 1.35, fontWeight: weight);

  static TextStyle mono(double size, Color color) =>
      GoogleFonts.jetBrainsMono(fontSize: size, color: color, height: 1.4);

  static TextStyle label(double size, Color color) => GoogleFonts.nunitoSans(
      fontSize: size, color: color, fontWeight: FontWeight.w800, letterSpacing: 0.6);
}

// ── Present mode: a crowded slide continues on the next page ───────────────
// The slides skill splits rather than shrinks, and the PowerPoint download
// does (deck_pptx.pages). Present mode used to shrink such a slide to fit:
// 30 points came out a third of normal size, unreadable (2026-12-17). The
// estimate below is the PowerPoint's: 0.46 em a character, 0.6 em in mono.

const double _presentSize = 20;
const double _presentWidth = 874;
// Shrinking to 70% is fine (the PowerPoint's 14 of 20 pt); beyond, split.
const double _minScale = 0.7;
// 14 lines of code fill the body at full size (18 pt mono, 1.4 line
// height); 18, the PowerPoint's piece, came out at 84% on the simulator.
const int _chunkLines = 14;

double _blockHeight(_SlideBlock b, double width) {
  const size = _presentSize;
  final double lines;
  if (b.mono) {
    lines = '\n'.allMatches(b.text).length + 1.0;
  } else {
    final perLine = ((width - size * 1.6) / (size * 0.46)).floor().clamp(1, 1000);
    lines = b.text
        .split('\n')
        .fold<double>(0, (n, l) => n + ((l.length / perLine).ceil().clamp(1, 1000)));
  }
  final lineHeight = b.mono ? (size - 2) * 1.4 : size * 1.35;
  return lines * lineHeight + size * 1.0 + 3 + size * 0.5;
}

double _bodyHeight(List<_SlideBlock> blocks, {required bool columns}) {
  double stack(Iterable<_SlideBlock> bs, double w) =>
      bs.fold(0.0, (h, b) => h + _blockHeight(b, w));
  final tall = blocks.where((b) => b.tall);
  final rest = blocks.where((b) => !b.tall);
  if (columns && tall.isNotEmpty && rest.isNotEmpty) {
    const w = _presentWidth - _presentSize * 1.1;
    final l = stack(rest, w * 0.6), r = stack(tall, w * 0.4);
    return l > r ? l : r;
  }
  return stack(blocks, _presentWidth);
}

/// Room for the body under the label and a title of `title`'s length.
double _bodyRoom(String title) {
  final titleLines = ((title.length * 0.5 * 30) / _presentWidth).ceil().clamp(1, 4);
  return 540 - 29 - 22 - 17 - 6 - titleLines * 36 - 18;
}

/// Whether `blocks` fit at `scale` of full size or more. A slide shrinks to
/// 70% before it splits; once split, each part fits at full size.
bool _fitsPage(List<_SlideBlock> blocks, String title,
        {required bool columns, double scale = 1}) =>
    blocks.isEmpty || _bodyHeight(blocks, columns: columns) * scale <= _bodyRoom(title);

/// A long program, output or table in slide-sized pieces (a table repeats
/// its header row).
List<_SlideBlock> _splitBlock(_SlideBlock b) {
  if (!b.mono) return [b];
  final lines = b.text.split('\n');
  if (lines.length <= _chunkLines) return [b];
  final srcLines = b.kind == 'table' ? b.src.split('\n') : null;
  final out = <_SlideBlock>[];
  if (srcLines != null) {
    // The header and its |---| rule lead every piece.
    final head = srcLines.take(2).toList();
    final rows = srcLines.skip(2).toList();
    for (var k = 0; k < rows.length; k += _chunkLines - 1) {
      final chunk = [...head, ...rows.skip(k).take(_chunkLines - 1)];
      out.add(_slideBlocks(chunk.join('\n')).first);
    }
    return out;
  }
  final fence = b.kind == 'output' ? 'output' : '';
  for (var k = 0; k < lines.length; k += _chunkLines) {
    final chunk = lines.skip(k).take(_chunkLines).join('\n');
    out.add(_SlideBlock(chunk, kind: b.kind, src: '```$fence\n$chunk\n```'));
  }
  return out;
}

/// A slide as Present mode shows it: itself, or in parts that each fit.
List<Map<String, dynamic>> _presentPages(Map<String, dynamic> slide) {
  final title = _cleanText(slide['title']?.toString() ?? 'Untitled');
  final blocks = _slideBlocks(slide['body_md']?.toString() ?? '');
  if (_fitsPage(blocks, title, columns: true, scale: _minScale)) return [slide];
  final cont = '$title (continued)';
  final pieces = [for (final b in blocks) ..._splitBlock(b)];
  final out = <List<_SlideBlock>>[[]];
  for (final p in pieces) {
    if (out.last.isNotEmpty &&
        !_fitsPage([...out.last, p], out.length == 1 ? title : cont, columns: false)) {
      out.add([]);
    }
    out.last.add(p);
  }
  // Spread the boxes evenly over that many pages when they fit.
  final k = out.length;
  final even = <List<_SlideBlock>>[];
  var start = 0;
  for (var j = 0; j < k; j++) {
    final n = pieces.length ~/ k + (j < pieces.length % k ? 1 : 0);
    even.add(pieces.sublist(start, start + n));
    start += n;
  }
  final pages = even.asMap().entries.every((e) => e.value.isNotEmpty &&
          _fitsPage(e.value, e.key == 0 ? title : cont, columns: false))
      ? even
      : out;
  return [
    for (var n = 0; n < pages.length; n++)
      {
        ...slide,
        'title': n == 0 ? title : cont,
        'body_md': pages[n].map((b) => b.src).join('\n'),
        if (n > 0) 'speaker_notes': '',
        // Pieces of one program stay in reading order, one column.
        '_one_column': true,
      },
  ];
}

class _SlideBody extends StatelessWidget {
  final String markdown;

  /// How many boxes are showing (Present mode); null shows them all.
  final int? reveal;

  /// Body text size; code is 2 smaller (the skill's 40 / 30 px pair).
  final double size;

  /// Present mode: a tall working ladder sits in a column on the right
  /// (the PowerPoint does the same); the click order doesn't change.
  final bool columns;

  /// The dark cover and closing slides: light text, no boxes.
  final bool dark;

  const _SlideBody({
    required this.markdown,
    this.reveal,
    this.size = 15,
    this.columns = false,
    this.dark = false,
  });

  @override
  Widget build(BuildContext context) {
    // The AI's body_md is "- bullet\n- bullet\n…" markdown, with fenced
    // blocks for programs and their outputs. Each line or block is a box —
    // a single long unwrapped line used to paint Flutter's overflow stripes.
    final blocks = _slideBlocks(markdown);
    if (blocks.isEmpty) return const SizedBox.shrink();
    final shown = reveal ?? blocks.length;
    Widget item(int i) =>
        // Fly In, from bottom, 0.5 s: the box and its text together.
        AnimatedSlide(
          offset: i < shown ? Offset.zero : const Offset(0, 0.8),
          duration: const Duration(milliseconds: 500),
          curve: Curves.easeOut,
          child: AnimatedOpacity(
            opacity: i < shown ? 1 : 0,
            duration: const Duration(milliseconds: 500),
            curve: Curves.easeOut,
            child: _box(blocks[i], current: reveal != null && i == shown - 1),
          ),
        );
    Widget stack(Iterable<int> idx) => Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [for (final i in idx) item(i)],
        );
    final all = List<int>.generate(blocks.length, (i) => i);
    final tall = all.where((i) => blocks[i].tall).toList();
    final rest = all.where((i) => !blocks[i].tall).toList();
    if (columns && tall.isNotEmpty && rest.isNotEmpty) {
      return Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(flex: 60, child: stack(rest)),
          SizedBox(width: size * 1.1),
          Expanded(flex: 40, child: stack(tall)),
        ],
      );
    }
    return stack(all);
  }

  Widget _box(_SlideBlock b, {required bool current}) {
    final mono = size - 2;
    if (dark) {
      return Padding(
        padding: EdgeInsets.only(bottom: size * 0.3),
        child: Text.rich(
          TextSpan(children: _inlineSpans(b.md, _Look.body(size, color: _Look.tint), mono)),
          style: _Look.body(size, color: _Look.tint),
        ),
      );
    }
    final Color bg;
    final TextStyle style;
    switch (b.kind) {
      case 'code':
        bg = _Look.codeBg;
        style = _Look.mono(mono, _Look.codeText);
        break;
      case 'output':
        bg = _Look.outBg;
        style = _Look.mono(mono, _Look.outText);
        break;
      case 'table':
        bg = Colors.white;
        style = _Look.mono(mono, _Look.ink);
        break;
      case 'answer':
        bg = _Look.answerBg;
        style = _Look.body(size);
        break;
      default:
        bg = _Look.tint;
        style = _Look.body(size);
    }
    // The box just revealed wears a thick yellow outline; answers a thin one.
    final Color edge = current
        ? _Look.yellow
        : b.kind == 'answer'
            ? _Look.yellow
            : b.kind == 'table'
                ? _Look.ink.withValues(alpha: 0.5)
                : Colors.transparent;
    return Container(
      margin: EdgeInsets.only(bottom: size * 0.5),
      padding: EdgeInsets.symmetric(horizontal: size * 0.8, vertical: size * 0.5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(size * 0.6),
        border: Border.all(color: edge, width: current ? 3 : 1.5),
      ),
      child: b.mono
          // Programs and working keep their lines; scroll sideways if wide.
          ? SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: b.kind == 'table'
                  // The header row bold, as in the PowerPoint.
                  ? Text.rich(
                      TextSpan(children: [
                        TextSpan(
                            text: b.text.split('\n').first,
                            style: const TextStyle(fontWeight: FontWeight.w800)),
                        if (b.text.contains('\n'))
                          TextSpan(text: b.text.substring(b.text.indexOf('\n'))),
                      ]),
                      style: style,
                      softWrap: false,
                    )
                  : Text(b.text, style: style, softWrap: false),
            )
          : Text.rich(
              TextSpan(children: _inlineSpans(b.md, style, mono)),
              style: style,
              softWrap: true,
            ),
    );
  }
}

/// The slide as the class sees it in Present mode: a 960 x 540 canvas (the
/// skill's 1920 x 1080 at half scale, as PowerPoint's points) scaled to the
/// screen, so text is as big on a projector as in the PowerPoint download.
class _PresentSlide extends StatelessWidget {
  final Map<String, dynamic> slide;
  final String label;
  final bool dark;
  final int? reveal;

  const _PresentSlide({
    required this.slide,
    required this.label,
    required this.dark,
    this.reveal,
  });

  @override
  Widget build(BuildContext context) {
    final title = _cleanText(slide['title']?.toString() ?? 'Untitled');
    final body = slide['body_md']?.toString() ?? '';
    return ClipRRect(
      borderRadius: BorderRadius.circular(6),
      child: Container(
        width: 960,
        height: 540,
        color: dark ? _Look.ink : _Look.paper,
        padding: dark
            ? const EdgeInsets.fromLTRB(43, 108, 43, 30)
            : const EdgeInsets.fromLTRB(43, 29, 43, 22),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (label.isNotEmpty)
              Text(label.toUpperCase(),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: _Look.label(13, dark ? _Look.yellow : _Look.blue)),
            if (dark) ...[
              const SizedBox(height: 22),
              Container(width: 100, height: 9, color: _Look.yellow),
              const SizedBox(height: 18),
              Text(title, style: _Look.head(48, color: Colors.white)),
              const SizedBox(height: 26),
            ] else ...[
              const SizedBox(height: 6),
              Text(title, style: _Look.head(30)),
              const SizedBox(height: 18),
            ],
            Expanded(
              // A crowded slide shrinks to fit rather than running off.
              child: FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.topLeft,
                child: SizedBox(
                  width: 874,
                  child: _SlideBody(
                    markdown: body,
                    reveal: reveal,
                    size: 20,
                    columns: slide['_one_column'] != true,
                    dark: dark,
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SlideCard extends StatelessWidget {
  final int index;
  final int total;
  final Map<String, dynamic> slide;

  /// "Mathematics · Grade 8 · Cubes and Cube Roots", the slide's top label.
  final String label;

  const _SlideCard({
    required this.index,
    required this.total,
    required this.slide,
    this.label = '',
  });

  @override
  Widget build(BuildContext context) {
    final title = _cleanText(slide['title']?.toString() ?? 'Untitled');
    final body = slide['body_md']?.toString() ?? '';
    final notes = _cleanText(slide['speaker_notes']?.toString() ?? '');
    // The cover and closing slides are dark, as in the skill and the PowerPoint.
    final dark = index == 0 || index == total - 1;
    final fg = dark ? Colors.white : _Look.ink;
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 4),
      decoration: BoxDecoration(
        color: dark ? _Look.ink : _Look.paper,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: _Look.ink.withValues(alpha: 0.12)),
        boxShadow: [
          BoxShadow(
            color: _Look.ink.withValues(alpha: 0.10),
            blurRadius: 12,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SizedBox(height: 16),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20),
            child: Row(
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: dark ? Colors.white.withValues(alpha: 0.1) : _Look.tint,
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    'Slide ${index + 1} of $total',
                    style: _Look.label(11, dark ? _Look.yellow : _Look.blue),
                  ),
                ),
                if ((slide['last_edited_by_username']?.toString() ?? '').isNotEmpty) ...[
                  const Spacer(),
                  Text(
                    '✏️  ${slide['last_edited_by_username']}',
                    style: _Look.body(10,
                        color: dark ? _Look.tint : AppColors.textMuted),
                  ),
                ],
              ],
            ),
          ),
          if (label.isNotEmpty)
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 0),
              child: Text(
                label.toUpperCase(),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: _Look.label(10, dark ? _Look.yellow : _Look.blue),
              ),
            ),
          if (dark)
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 10, 20, 0),
              child: Align(
                alignment: Alignment.centerLeft,
                child: Container(width: 48, height: 5, color: _Look.yellow),
              ),
            ),
          const SizedBox(height: 8),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20),
            child: Text(title, style: _Look.head(dark ? 26 : 22, color: fg)),
          ),
          const SizedBox(height: 14),
          // Body + speaker notes share ONE scrollable region. The card can be
          // squeezed very short (the viewer competes with the banner, progress
          // bar and period-logs strip), so anything variable must live inside a
          // single scroll view — otherwise the fixed chrome (title + divider +
          // notes header) alone overflows the card. Notes scroll inline below
          // the body rather than being pinned.
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  _SlideBody(markdown: body, dark: dark),
                  if (notes.trim().isNotEmpty)
                    _SpeakerNotes(notes: notes, dark: dark),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _SpeakerNotes extends StatelessWidget {
  final String notes;
  final bool dark;
  const _SpeakerNotes({required this.notes, this.dark = false});

  @override
  Widget build(BuildContext context) {
    final muted = dark ? _Look.tint : AppColors.textSecondary;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const SizedBox(height: 12),
        Divider(color: (dark ? Colors.white : _Look.ink).withValues(alpha: 0.15)),
        Row(
          children: [
            const Text('🎤', style: TextStyle(fontSize: 12)),
            const SizedBox(width: 6),
            Text('SPEAKER NOTES',
                style: _Look.label(10, dark ? _Look.yellow : _Look.blue)),
          ],
        ),
        const SizedBox(height: 4),
        Text(
          notes,
          style: _Look.body(12, color: muted)
              .copyWith(fontStyle: FontStyle.italic, height: 1.4),
        ),
      ],
    );
  }
}

class _PeriodLogsStrip extends StatelessWidget {
  final List<Map<String, dynamic>> logs;
  // The viewing teacher — only their own logs get an edit affordance.
  final int? currentTeacherId;
  final void Function(Map<String, dynamic> log) onEdit;
  const _PeriodLogsStrip({
    required this.logs,
    required this.currentTeacherId,
    required this.onEdit,
  });

  @override
  Widget build(BuildContext context) {
    if (logs.isEmpty) return const SizedBox.shrink();
    return Container(
      height: 78,
      decoration: BoxDecoration(
        color: AppColors.cardBackground,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.divider),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: logs.length,
        separatorBuilder: (_, __) => const SizedBox(width: 8),
        itemBuilder: (_, i) {
          final l = logs[i];
          final date = DateTime.tryParse(l['period_date']?.toString() ?? '');
          final canEdit = currentTeacherId != null &&
              l['teacher_id'] == currentTeacherId;
          return InkWell(
            onTap: canEdit ? () => onEdit(l) : null,
            borderRadius: BorderRadius.circular(8),
            child: Container(
              width: 150,
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: AppColors.iconContainer,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Text(
                        date != null ? DateFormat('MMM d').format(date) : '—',
                        style: GoogleFonts.poppins(
                          fontSize: 11, fontWeight: FontWeight.w700,
                          color: AppColors.primary,
                        ),
                      ),
                      if (canEdit) ...[
                        const Spacer(),
                        const Icon(Icons.edit_outlined,
                            size: 13, color: AppColors.textMuted),
                      ],
                    ],
                  ),
                  Text(
                    l['teacher_username']?.toString() ?? '—',
                    style: GoogleFonts.poppins(
                      fontSize: 10, color: AppColors.textSecondary,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 2),
                  Text(
                    'slides ${l['slides_covered_from']}–${l['slides_covered_to']}',
                    style: GoogleFonts.poppins(
                      fontSize: 10, color: AppColors.textPrimary,
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

// ── Adopt + dialogs ──────────────────────────────────────────────────────────

Future<void> _adoptThisDeck(
  BuildContext context, WidgetRef ref, int presentationId,
) async {
  try {
    final api = ref.read(apiClientProvider);
    await api.adoptPresentation(presentationId);
    // Refresh the open detail screen so it flips to "adopted" mode, plus
    // the dashboard list and the library tab where adopter counts live.
    ref.invalidate(presentationDetailProvider(presentationId));
    try { ref.invalidate(presentationListProvider); } catch (_) {}
    try { ref.invalidate(presentationLibraryProvider); } catch (_) {}
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Added to your dashboard.')),
    );
  } on DioException catch (e) {
    final body = e.response?.data;
    final msg = body is Map && body['detail'] is String
        ? body['detail'] as String
        : apiErrorMessage(e);
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(msg), backgroundColor: AppColors.error),
    );
  } catch (e) {
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Adopt failed: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error),
    );
  }
}

Future<void> _unadoptThisDeck(
  BuildContext context, WidgetRef ref, int presentationId,
) async {
  final confirmed = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(
        'Remove from dashboard?',
        style: GoogleFonts.poppins(fontSize: 16, fontWeight: FontWeight.w700),
      ),
      content: Text(
        'This deck will be taken off your dashboard and your period logs '
        'for it will be cleared. The presentation itself stays in the '
        'library, and you can adopt it again later.',
        style: GoogleFonts.poppins(fontSize: 12, height: 1.35),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx, false),
          child: const Text('Cancel'),
        ),
        HoldToConfirmButton(
          label: 'Remove',
          onConfirmed: () => Navigator.pop(ctx, true),
        ),
      ],
    ),
  );
  if (confirmed != true) return;

  try {
    final api = ref.read(apiClientProvider);
    await api.unadoptPresentation(presentationId);
    ref.invalidate(presentationDetailProvider(presentationId));
    try { ref.invalidate(presentationListProvider); } catch (_) {}
    try { ref.invalidate(presentationLibraryProvider); } catch (_) {}
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Removed from your dashboard.')),
    );
  } on DioException catch (e) {
    final body = e.response?.data;
    final msg = body is Map && body['detail'] is String
        ? body['detail'] as String
        : apiErrorMessage(e);
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(msg), backgroundColor: AppColors.error),
    );
  } catch (e) {
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Remove failed: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error),
    );
  }
}

Future<void> _showPeriodLogDialog(
  BuildContext context,
  WidgetRef ref,
  Map<String, dynamic> data,
  int viewerIndex,
) async {
  final id = data['id'] as int;
  final total = data['total_slides'] as int? ?? 0;
  final myCurrent = data['my_current_slide_index'] as int? ?? 0;
  // Default to the slide currently displayed in the viewer, or the suggested
  // end of next period, whichever is larger.
  final suggested = (data['my_slides_per_period_suggested'] as int? ?? 0);
  int slidesCoveredTo = (viewerIndex + 1).clamp(
    myCurrent,
    total > 0 ? total : 0,
  );
  if (slidesCoveredTo < myCurrent + suggested && suggested > 0) {
    slidesCoveredTo =
        (myCurrent + suggested).clamp(myCurrent, total > 0 ? total : 0);
  }
  final notesCtrl = TextEditingController();
  bool submitting = false;

  await showDialog<void>(
    context: context,
    builder: (_) => StatefulBuilder(
      builder: (ctx, setSt) => AlertDialog(
        title: Text(
          'Log period',
          style: GoogleFonts.poppins(fontSize: 16, fontWeight: FontWeight.w700),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'How many slides did you teach today?',
              style: GoogleFonts.poppins(fontSize: 12),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                IconButton(
                  tooltip: 'One slide fewer',
                  icon: const Icon(Icons.remove),
                  onPressed: slidesCoveredTo <= myCurrent
                      ? null
                      : () => setSt(() => slidesCoveredTo--),
                ),
                Expanded(
                  child: Center(
                    child: Text(
                      'Cover up to slide $slidesCoveredTo of $total',
                      style: GoogleFonts.poppins(
                        fontSize: 14, fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
                IconButton(
                  tooltip: 'One slide more',
                  icon: const Icon(Icons.add),
                  onPressed: slidesCoveredTo >= total
                      ? null
                      : () => setSt(() => slidesCoveredTo++),
                ),
              ],
            ),
            Text(
              'You were at slide $myCurrent before this period.',
              style: GoogleFonts.poppins(
                fontSize: 11, color: AppColors.textMuted,
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: notesCtrl,
              maxLines: 3,
              maxLength: 500,
              inputFormatters: const [CodePointLimit(500)],
              buildCounter: codePointCounter(() => notesCtrl.text, 500),
              decoration: const InputDecoration(
                labelText: 'Notes (optional)',
                isDense: true,
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: submitting ? null : () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: submitting
                ? null
                : () async {
                    if (submitting) return;
                    setSt(() => submitting = true);
                    try {
                      final api = ref.read(apiClientProvider);
                      final today = DateFormat('yyyy-MM-dd')
                          .format(DateTime.now());
                      await api.logPresentationPeriod(
                        id,
                        periodDate: today,
                        slidesCoveredTo: slidesCoveredTo,
                        notes: notesCtrl.text.trim().isEmpty
                            ? null
                            : notesCtrl.text.trim(),
                      );
                      ref.invalidate(presentationDetailProvider(id));
                      ref.invalidate(presentationListProvider);
                      if (ctx.mounted) Navigator.pop(ctx);
                      // A quiz is auto-generated for any newly-covered slides;
                      // point the teacher at the Tests tab to watch progress.
                      if (slidesCoveredTo > myCurrent && context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text(
                                'Quiz is generating from your slides — '
                                'check the Tests tab.'),
                          ),
                        );
                      }
                    } on DioException catch (e) {
                      final body = e.response?.data;
                      final msg = body is Map && body['detail'] is String
                          ? body['detail'] as String
                          : 'Failed to log period.';
                      if (ctx.mounted) {
                        ScaffoldMessenger.of(ctx).showSnackBar(
                          SnackBar(content: Text(msg),
                              backgroundColor: AppColors.error),
                        );
                      }
                      setSt(() => submitting = false);
                    } catch (e) {
                      if (ctx.mounted) {
                        ScaffoldMessenger.of(ctx).showSnackBar(
                          SnackBar(content: Text('Error: ${apiErrorMessage(e)}'),
                              backgroundColor: AppColors.error),
                        );
                      }
                      setSt(() => submitting = false);
                    }
                  },
            child: submitting
                ? const SizedBox(
                    height: 16, width: 16,
                    child: CircularProgressIndicator(
                      strokeWidth: 2, color: Colors.white,
                    ),
                  )
                : const Text('Save'),
          ),
        ],
      ),
    ),
  );
}

/// Edit a previously-logged period. Corrects the record only — unlike logging
/// a new period this never generates an online test.
Future<void> _showEditPeriodLogDialog(
  BuildContext context,
  WidgetRef ref,
  int presentationId,
  Map<String, dynamic> log,
  int total,
) async {
  final logId = log['id'] as int;
  // The period's starting slide is fixed; only its end is editable, and it
  // can't drop below where the period began.
  final slidesFrom = log['slides_covered_from'] as int? ?? 0;
  int slidesCoveredTo = (log['slides_covered_to'] as int? ?? slidesFrom)
      .clamp(slidesFrom, total > 0 ? total : slidesFrom);
  final notesCtrl =
      TextEditingController(text: log['notes']?.toString() ?? '');
  bool submitting = false;

  await showDialog<void>(
    context: context,
    builder: (_) => StatefulBuilder(
      builder: (ctx, setSt) => AlertDialog(
        title: Text(
          'Edit period log',
          style: GoogleFonts.poppins(fontSize: 16, fontWeight: FontWeight.w700),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'How many slides did this period cover?',
              style: GoogleFonts.poppins(fontSize: 12),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                IconButton(
                  tooltip: 'One slide fewer',
                  icon: const Icon(Icons.remove),
                  onPressed: slidesCoveredTo <= slidesFrom
                      ? null
                      : () => setSt(() => slidesCoveredTo--),
                ),
                Expanded(
                  child: Center(
                    child: Text(
                      'Cover up to slide $slidesCoveredTo of $total',
                      style: GoogleFonts.poppins(
                        fontSize: 14, fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
                IconButton(
                  tooltip: 'One slide more',
                  icon: const Icon(Icons.add),
                  onPressed: slidesCoveredTo >= total
                      ? null
                      : () => setSt(() => slidesCoveredTo++),
                ),
              ],
            ),
            Text(
              'This period started at slide $slidesFrom.',
              style: GoogleFonts.poppins(
                fontSize: 11, color: AppColors.textMuted,
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: notesCtrl,
              maxLines: 3,
              maxLength: 500,
              inputFormatters: const [CodePointLimit(500)],
              buildCounter: codePointCounter(() => notesCtrl.text, 500),
              decoration: const InputDecoration(
                labelText: 'Notes (optional)',
                isDense: true,
              ),
            ),
            const SizedBox(height: 4),
            Row(
              children: [
                const Icon(Icons.info_outline, size: 13, color: AppColors.textMuted),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    'Editing updates this log only — it won\'t generate a new quiz.',
                    style: GoogleFonts.poppins(
                      fontSize: 10.5, color: AppColors.textMuted,
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: submitting ? null : () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: submitting
                ? null
                : () async {
                    if (submitting) return;
                    setSt(() => submitting = true);
                    try {
                      final api = ref.read(apiClientProvider);
                      await api.updatePresentationPeriodLog(
                        presentationId,
                        logId,
                        slidesCoveredTo: slidesCoveredTo,
                        // Always sent (even empty) so notes can be cleared.
                        notes: notesCtrl.text.trim(),
                      );
                      ref.invalidate(
                          presentationDetailProvider(presentationId));
                      ref.invalidate(presentationListProvider);
                      if (ctx.mounted) Navigator.pop(ctx);
                      if (context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(content: Text('Period log updated.')),
                        );
                      }
                    } on DioException catch (e) {
                      final body = e.response?.data;
                      final msg = body is Map && body['detail'] is String
                          ? body['detail'] as String
                          : 'Failed to update period log.';
                      if (ctx.mounted) {
                        ScaffoldMessenger.of(ctx).showSnackBar(
                          SnackBar(content: Text(msg),
                              backgroundColor: AppColors.error),
                        );
                      }
                      setSt(() => submitting = false);
                    } catch (e) {
                      if (ctx.mounted) {
                        ScaffoldMessenger.of(ctx).showSnackBar(
                          SnackBar(content: Text('Error: ${apiErrorMessage(e)}'),
                              backgroundColor: AppColors.error),
                        );
                      }
                      setSt(() => submitting = false);
                    }
                  },
            child: submitting
                ? const SizedBox(
                    height: 16, width: 16,
                    child: CircularProgressIndicator(
                      strokeWidth: 2, color: Colors.white,
                    ),
                  )
                : const Text('Save changes'),
          ),
        ],
      ),
    ),
  );
}

Future<void> _showEditSlideDialog(
  BuildContext context,
  WidgetRef ref,
  int presentationId,
  Map<String, dynamic> slide,
) async {
  final titleCtrl =
      TextEditingController(text: slide['title']?.toString() ?? '');
  final bodyCtrl =
      TextEditingController(text: slide['body_md']?.toString() ?? '');
  final notesCtrl =
      TextEditingController(text: slide['speaker_notes']?.toString() ?? '');
  bool submitting = false;

  await showDialog<void>(
    context: context,
    builder: (_) => StatefulBuilder(
      builder: (ctx, setSt) => AlertDialog(
        title: Text(
          'Edit slide',
          style: GoogleFonts.poppins(fontSize: 16, fontWeight: FontWeight.w700),
        ),
        content: SizedBox(
          width: 480,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: titleCtrl,
                  // Same limits as the server (PresentationSlidePatch).
                  maxLength: 300,
                  inputFormatters: const [CodePointLimit(300)],
                  buildCounter: codePointCounter(() => titleCtrl.text, 300),
                  decoration: const InputDecoration(labelText: 'Title'),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: bodyCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Body (markdown)',
                  ),
                  maxLines: 6,
                  maxLength: 10000,
                  inputFormatters: const [CodePointLimit(10000)],
                  buildCounter: codePointCounter(() => bodyCtrl.text, 10000),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: notesCtrl,
                  decoration:
                      const InputDecoration(labelText: 'Speaker notes'),
                  maxLines: 3,
                  maxLength: 5000,
                  inputFormatters: const [CodePointLimit(5000)],
                  buildCounter: codePointCounter(() => notesCtrl.text, 5000),
                ),
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: submitting ? null : () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: submitting
                ? null
                : () async {
                    if (submitting) return;
                    setSt(() => submitting = true);
                    try {
                      final api = ref.read(apiClientProvider);
                      await api.patchPresentationSlide(
                        presentationId,
                        slide['id'] as int,
                        title: titleCtrl.text.trim(),
                        bodyMd: bodyCtrl.text,
                        speakerNotes: notesCtrl.text,
                      );
                      ref.invalidate(presentationDetailProvider(presentationId));
                      if (ctx.mounted) Navigator.pop(ctx);
                    } catch (e) {
                      if (ctx.mounted) {
                        ScaffoldMessenger.of(ctx).showSnackBar(
                          SnackBar(content: Text('Save failed: ${apiErrorMessage(e)}'),
                              backgroundColor: AppColors.error),
                        );
                      }
                      setSt(() => submitting = false);
                    }
                  },
            child: submitting
                ? const SizedBox(
                    height: 16, width: 16,
                    child: CircularProgressIndicator(
                      strokeWidth: 2, color: Colors.white,
                    ),
                  )
                : const Text('Save'),
          ),
        ],
      ),
    ),
  );
}
