import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:intl/intl.dart';

import '../../../core/api/api_client.dart';
import '../../../core/providers/school_subjects_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../providers/presentation_provider.dart';
import '../widgets/existing_presentation.dart';
import '../widgets/teacher_scaffold.dart';
import '../../../core/utils/api_error.dart';
import 'package:mindforge/core/utils/text_limit.dart';

class AutoPresentationUploadScreen extends ConsumerWidget {
  const AutoPresentationUploadScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return DefaultTabController(
      length: 3,
      child: TeacherScaffold(
        backgroundColor: AppColors.background,
        appBar: AppBar(
          title: Text(
            'New Presentation',
            style: GoogleFonts.poppins(
              fontSize: 16, fontWeight: FontWeight.w700, color: Colors.white,
            ),
          ),
          backgroundColor: AppColors.primary,
          bottom: TabBar(
            isScrollable: true,
            labelColor: Colors.white,
            unselectedLabelColor: Colors.white60,
            indicatorColor: AppColors.accent,
            tabs: const [
              Tab(text: 'Pick from Database'),
              Tab(text: 'AI from PDF'),
              Tab(text: 'Upload Slides'),
            ],
          ),
        ),
        body: const TabBarView(
          children: [
            _PickFromDatabaseTab(),
            _UploadNewTab(),
            _UploadDeckTab(),
          ],
        ),
      ),
    );
  }
}

// ── Pick from database ───────────────────────────────────────────────────────

class _PickFromDatabaseTab extends ConsumerStatefulWidget {
  const _PickFromDatabaseTab();

  @override
  ConsumerState<_PickFromDatabaseTab> createState() =>
      _PickFromDatabaseTabState();
}

class _PickFromDatabaseTabState extends ConsumerState<_PickFromDatabaseTab> {
  int? _gradeFilter;
  String _subjectFilter = '';
  int? _submittingRow;

  @override
  Widget build(BuildContext context) {
    final chaptersAsync = ref.watch(availableChaptersProvider);

    return Column(
      children: [
        // Filter bar
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 6),
          child: Row(
            children: [
              Expanded(
                child: DropdownButtonFormField<int?>(
                  initialValue: _gradeFilter,
                  decoration: const InputDecoration(
                    labelText: 'Grade',
                    isDense: true,
                  ),
                  items: const [
                    DropdownMenuItem(value: null, child: Text('All')),
                    DropdownMenuItem(value: 8, child: Text('Grade 8')),
                    DropdownMenuItem(value: 9, child: Text('Grade 9')),
                    DropdownMenuItem(value: 10, child: Text('Grade 10')),
                  ],
                  onChanged: (v) => setState(() => _gradeFilter = v),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                flex: 2,
                child: TextField(
                  decoration: const InputDecoration(
                    labelText: 'Subject filter',
                    isDense: true,
                  ),
                  onChanged: (v) =>
                      setState(() => _subjectFilter = v.trim().toLowerCase()),
                ),
              ),
            ],
          ),
        ),
        // List
        Expanded(
          child: RefreshIndicator(
            onRefresh: () async => ref.invalidate(availableChaptersProvider),
            child: chaptersAsync.when(
              loading: () => const ShimmerList(showAvatar: false),
              error: (e, _) => ErrorView(
                error: e,
                onRetry: () => ref.invalidate(availableChaptersProvider),
              ),
              data: (rows) {
                final filtered = rows.where((r) {
                  if (_gradeFilter != null && r['grade'] != _gradeFilter) {
                    return false;
                  }
                  if (_subjectFilter.isNotEmpty &&
                      !(r['subject'] as String? ?? '')
                          .toLowerCase()
                          .contains(_subjectFilter)) {
                    return false;
                  }
                  return true;
                }).toList();
                if (filtered.isEmpty) {
                  return _EmptyChapterState(
                    hasAny: rows.isNotEmpty,
                  );
                }
                return ListView.separated(
                  padding: const EdgeInsets.fromLTRB(12, 4, 12, 16),
                  itemCount: filtered.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 8),
                  itemBuilder: (_, i) {
                    final c = filtered[i];
                    final chapterId = c['chapter_document_id'] as int?;
                    final existing = c['existing'] as Map<String, dynamic>?;
                    final existingId = c['existing_presentation_id'] as int?;
                    // One row is one chapter; a deck with no chapter PDF in
                    // the database is told apart by the deck's own id.
                    final rowKey = chapterId ?? -existingId!;
                    return _ChapterRow(
                      data: c,
                      existing: existing,
                      submitting: _submittingRow == rowKey,
                      onUse: existingId == null
                          ? null
                          : () => _run(rowKey,
                              () => adoptAndOpen(context, ref, existingId)),
                      onOpen: existingId == null
                          ? null
                          : () => context.go(
                              '${RouteNames.teacherDashboard}/presentations/$existingId'),
                      onGenerate: chapterId == null
                          ? null
                          : () => _generate(chapterId, existing),
                    );
                  },
                );
              },
            ),
          ),
        ),
      ],
    );
  }

  Future<void> _generate(
      int chapterDocumentId, Map<String, dynamic>? existing) async {
    var replace = false;
    if (existing != null && existing['status'] == 'READY') {
      final choice = await askOldOrNew(context, existing);
      if (choice == null || !mounted) return;
      if (choice == DeckChoice.useOld) {
        return _run(
            chapterDocumentId,
            () => adoptAndOpen(
                context, ref, existing['presentation_id'] as int));
      }
      replace = true;
    }
    await _run(chapterDocumentId, () async {
      final result = await ref
          .read(apiClientProvider)
          .createPresentationFromChapter(
              chapterDocumentId: chapterDocumentId, replace: replace);
      ref.invalidate(availableChaptersProvider);
      ref.invalidate(presentationListProvider);
      ref.invalidate(presentationLibraryProvider);
      if (!mounted) return;
      context.go('${RouteNames.teacherDashboard}/presentations/'
          '${result['presentation_id']}');
    });
  }

  Future<void> _run(int rowKey, Future<void> Function() job) async {
    if (_submittingRow != null) return;
    setState(() => _submittingRow = rowKey);
    try {
      await job();
    } catch (e) {
      _showError(apiErrorMessage(e));
    } finally {
      if (mounted) setState(() => _submittingRow = null);
    }
  }

  void _showError(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(msg), backgroundColor: AppColors.error),
    );
  }
}

class _ChapterRow extends StatelessWidget {
  final Map<String, dynamic> data;
  final Map<String, dynamic>? existing;
  final bool submitting;
  final VoidCallback? onUse;
  final VoidCallback? onOpen;
  final VoidCallback? onGenerate;

  const _ChapterRow({
    required this.data,
    required this.existing,
    required this.submitting,
    required this.onUse,
    required this.onOpen,
    required this.onGenerate,
  });

  Widget _button(String label, IconData icon, VoidCallback? onTap,
      {bool filled = false}) {
    final child = FittedBox(
      fit: BoxFit.scaleDown,
      child: Text(label,
          style: GoogleFonts.poppins(
              fontSize: 12, fontWeight: FontWeight.w600)),
    );
    return Expanded(
      child: filled
          ? FilledButton.icon(
              onPressed: submitting ? null : onTap,
              icon: submitting
                  ? const SizedBox(
                      height: 14, width: 14,
                      child: CircularProgressIndicator(
                          strokeWidth: 2, color: Colors.white),
                    )
                  : Icon(icon, size: 16),
              label: child,
              style: FilledButton.styleFrom(backgroundColor: AppColors.accent),
            )
          : OutlinedButton.icon(
              onPressed: submitting ? null : onTap,
              icon: Icon(icon, size: 16),
              label: child,
            ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final deckStatus = existing?['status'] as String?;
    final hasExisting = existing != null;
    final isReady = deckStatus == 'READY';
    final isProcessing = deckStatus == 'PROCESSING';
    final created = DateTime.tryParse(data['created_at']?.toString() ?? '')?.toLocal();

    return Container(
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
      decoration: BoxDecoration(
        color: AppColors.cardBackground,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.divider),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppColors.iconContainer,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  'Grade ${data['grade']} · ${data['subject']}',
                  style: GoogleFonts.poppins(
                    fontSize: 11, fontWeight: FontWeight.w600,
                    color: AppColors.primary,
                  ),
                ),
              ),
              const Spacer(),
              if (hasExisting)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                  decoration: BoxDecoration(
                    color: isReady
                        ? AppColors.success.withValues(alpha: 0.15)
                        : isProcessing
                            ? AppColors.warning.withValues(alpha: 0.15)
                            : AppColors.error.withValues(alpha: 0.15),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Text(
                    isReady
                        ? 'Presentation ready'
                        : isProcessing
                            ? 'Generating…'
                            : 'Failed',
                    style: GoogleFonts.poppins(
                      fontSize: 10, fontWeight: FontWeight.w700,
                      color: isReady
                          ? AppColors.success
                          : isProcessing
                              ? AppColors.warning
                              : AppColors.error,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            data['chapter_name']?.toString() ?? '—',
            style: GoogleFonts.poppins(
              fontSize: 14, fontWeight: FontWeight.w700,
              color: AppColors.textPrimary,
            ),
          ),
          Text(
            isReady
                ? deckSummary(existing!)
                : data['teacher_username'] == null
                    ? 'Being made now'
                    : 'Chapter uploaded by ${data['teacher_username']}'
                        '${created != null ? '  ·  ${DateFormat('d MMM').format(created)}' : ''}',
            style: GoogleFonts.poppins(
              fontSize: 11, color: AppColors.textMuted,
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              if (isReady) ...[
                _button('Use this one', Icons.replay, onUse, filled: true),
                if (onGenerate != null) ...[
                  const SizedBox(width: 8),
                  _button('Create new', Icons.auto_awesome, onGenerate),
                ],
              ] else if (isProcessing)
                _button('Open', Icons.open_in_new, onOpen)
              else if (hasExisting) ...[
                _button('See what failed', Icons.info_outline, onOpen),
                const SizedBox(width: 8),
                _button('Try again', Icons.refresh, onGenerate, filled: true),
              ] else
                _button('Generate presentation', Icons.auto_awesome,
                    onGenerate, filled: true),
            ],
          ),
        ],
      ),
    );
  }
}

class _EmptyChapterState extends StatelessWidget {
  final bool hasAny;
  const _EmptyChapterState({required this.hasAny});

  @override
  Widget build(BuildContext context) {
    return ListView(
      // ListView so it works with RefreshIndicator
      children: [
        const SizedBox(height: 60),
        const Center(
          child: Icon(Icons.library_books_outlined,
              size: 48, color: AppColors.textMuted),
        ),
        const SizedBox(height: 12),
        Center(
          child: Text(
            hasAny
                ? 'No chapters match your filter.'
                : 'No chapters in the school database yet.',
            style: GoogleFonts.poppins(
              fontSize: 13, fontWeight: FontWeight.w600,
              color: AppColors.textSecondary,
            ),
          ),
        ),
        const SizedBox(height: 4),
        Center(
          child: Text(
            hasAny
                ? 'Try clearing the filter, or make one on the "AI from PDF" or "Upload Slides" tab.'
                : 'Make one on the "AI from PDF" or "Upload Slides" tab, or add it via the Database screen.',
            textAlign: TextAlign.center,
            style: GoogleFonts.poppins(
                fontSize: 11, color: AppColors.textMuted),
          ),
        ),
      ],
    );
  }
}

// ── Upload new PDF ───────────────────────────────────────────────────────────

class _UploadNewTab extends ConsumerStatefulWidget {
  const _UploadNewTab();

  @override
  ConsumerState<_UploadNewTab> createState() => _UploadNewTabState();
}

class _UploadNewTabState extends ConsumerState<_UploadNewTab> {
  int _grade = 9;
  String? _subject;
  final _chapterCtrl = TextEditingController();
  PlatformFile? _picked;
  bool _submitting = false;

  @override
  void dispose() {
    _chapterCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickPdf() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf'],
      withData: true,
    );
    if (result == null || result.files.isEmpty) return;
    setState(() => _picked = result.files.first);
  }

  Future<void> _submit() async {
    if (_submitting) return;
    final subject = _subject;
    final chapter = _chapterCtrl.text.trim();
    if (subject == null || chapter.isEmpty || _picked == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Choose a subject, fill in the chapter, and pick a PDF.')),
      );
      return;
    }
    final bytes = _picked!.bytes;
    if (bytes == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not read PDF bytes — pick again.')),
      );
      return;
    }
    setState(() => _submitting = true);
    try {
      final api = ref.read(apiClientProvider);
      // The chapter's own deck first: it is kept for every year.
      final existing = await api.getExistingPresentation(
          grade: _grade, subject: subject, chapterName: chapter);
      if (!mounted) return;
      var replace = false;
      if (existing != null && existing['status'] == 'READY') {
        final choice = await askOldOrNew(context, existing);
        if (choice == null || !mounted) return;
        if (choice == DeckChoice.useOld) {
          await adoptAndOpen(
              context, ref, existing['presentation_id'] as int);
          return;
        }
        replace = true;
      }
      final result = await api.uploadChapterPresentation(
        grade: _grade,
        subject: subject,
        chapterName: chapter,
        fileBytes: bytes,
        filename: _picked!.name,
        replace: replace,
      );
      final id = result['presentation_id'] as int;
      ref.invalidate(presentationListProvider);
      ref.invalidate(availableChaptersProvider);
      if (!mounted) return;
      context.go('${RouteNames.teacherDashboard}/presentations/$id');
    } on DioException catch (e) {
      final body = e.response?.data;
      String msg;
      if (body is Map && body['detail'] is String) {
        msg = body['detail'] as String;
      } else if (body is Map && body['detail'] is List) {
        msg = (body['detail'] as List)
            .map((it) => (it is Map && it['msg'] is String) ? it['msg'] : '')
            .where((s) => (s as String).isNotEmpty)
            .join('\n');
        if (msg.isEmpty) {
          msg = apiErrorMessage(e);
        }
      } else {
        msg = apiErrorMessage(e);
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(msg), backgroundColor: AppColors.error),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Upload failed: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error),
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pickedLabel = _picked?.name ?? 'Tap to pick a PDF';
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        DropdownButtonFormField<int>(
          initialValue: _grade,
          decoration: const InputDecoration(
            labelText: 'Grade',
            prefixIcon: Icon(Icons.school_outlined),
          ),
          items: const [
            DropdownMenuItem(value: 8, child: Text('Grade 8')),
            DropdownMenuItem(value: 9, child: Text('Grade 9')),
            DropdownMenuItem(value: 10, child: Text('Grade 10')),
          ],
          onChanged: _submitting
              ? null
              : (v) => setState(() {
                    _grade = v ?? _grade;
                    _subject = subjectForGrade(
                        ref.read(schoolSubjectsProvider), _subject, _grade);
                  }),
        ),
        const SizedBox(height: 14),
        DropdownButtonFormField<String>(
          key: ValueKey('subject-$_grade'),
          initialValue: _subject,
          isExpanded: true,
          decoration: const InputDecoration(
            labelText: 'Subject',
            prefixIcon: Icon(Icons.menu_book_outlined),
          ),
          items: [
            for (final s in pickableSubjects(
                subjectNames(ref.watch(schoolSubjectsProvider), grade: _grade),
                keep: _subject))
              DropdownMenuItem(
                  value: s, child: Text(s, overflow: TextOverflow.ellipsis)),
          ],
          onChanged:
              _submitting ? null : (v) => setState(() => _subject = v),
        ),
        const SizedBox(height: 14),
        TextField(
          controller: _chapterCtrl,
          inputFormatters: const [CodePointLimit(300)],
          buildCounter: codePointCounter(() => _chapterCtrl.text, 300),
          enabled: !_submitting,
          decoration: const InputDecoration(
            labelText: 'Chapter name',
            hintText: 'e.g. Photosynthesis',
            prefixIcon: Icon(Icons.bookmark_border),
          ),
        ),
        const SizedBox(height: 20),
        InkWell(
          onTap: _submitting ? null : _pickPdf,
          borderRadius: BorderRadius.circular(12),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 18),
            decoration: BoxDecoration(
              color: _picked == null
                  ? AppColors.iconContainer
                  : AppColors.primary.withValues(alpha: 0.08),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(
                color: _picked == null ? AppColors.divider : AppColors.primary,
              ),
            ),
            child: Row(
              children: [
                Icon(
                  _picked == null
                      ? Icons.picture_as_pdf_outlined
                      : Icons.check_circle_outline,
                  color:
                      _picked == null ? AppColors.textMuted : AppColors.primary,
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    pickedLabel,
                    style: GoogleFonts.poppins(
                      fontSize: 13,
                      color: _picked == null
                          ? AppColors.textSecondary
                          : AppColors.primary,
                      fontWeight: FontWeight.w600,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (_picked != null)
                  IconButton(
                    tooltip: 'Remove file',
                    icon: const Icon(Icons.close, size: 18),
                    onPressed: _submitting
                        ? null
                        : () => setState(() => _picked = null),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 24),
        FilledButton(
          onPressed: _submitting ? null : _submit,
          style: FilledButton.styleFrom(
            backgroundColor: AppColors.accent,
            minimumSize: const Size(double.infinity, 50),
          ),
          child: _submitting
              ? const SizedBox(
                  height: 20, width: 20,
                  child: CircularProgressIndicator(
                      strokeWidth: 2, color: Colors.white),
                )
              : Text(
                  'Generate Presentation',
                  style: GoogleFonts.poppins(
                    fontSize: 14, fontWeight: FontWeight.w700,
                  ),
                ),
        ),
        const SizedBox(height: 10),
        Text(
          'Presentations are kept for the school. If this chapter already has '
          'one, you can use it instead of making it again.',
          style: GoogleFonts.poppins(
            fontSize: 11, color: AppColors.textMuted,
          ),
        ),
      ],
    );
  }
}

// ── Upload existing slides (.pptx / Google Slides) ───────────────────────────

class _UploadDeckTab extends ConsumerStatefulWidget {
  const _UploadDeckTab();

  @override
  ConsumerState<_UploadDeckTab> createState() => _UploadDeckTabState();
}

class _UploadDeckTabState extends ConsumerState<_UploadDeckTab> {
  // 8 slides/day is fixed on the backend for uploaded decks — surfaced here
  // so teachers understand how periods are estimated.
  static const int _slidesPerPeriod = 8;

  int _grade = 9;
  String? _subject;
  final _chapterCtrl = TextEditingController();
  PlatformFile? _picked;
  bool _submitting = false;

  @override
  void dispose() {
    _chapterCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickDeck() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pptx'],
      withData: true,
    );
    if (result == null || result.files.isEmpty) return;
    setState(() => _picked = result.files.first);
  }

  Future<void> _submit() async {
    if (_submitting) return;
    final subject = _subject;
    final chapter = _chapterCtrl.text.trim();
    if (subject == null || chapter.isEmpty || _picked == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
            content: Text('Choose a subject, fill in the chapter, and pick a .pptx file.')),
      );
      return;
    }
    final bytes = _picked!.bytes;
    if (bytes == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not read the file — pick again.')),
      );
      return;
    }
    setState(() => _submitting = true);
    try {
      final api = ref.read(apiClientProvider);
      // The chapter's own deck first: it is kept for every year.
      final existing = await api.getExistingPresentation(
          grade: _grade, subject: subject, chapterName: chapter);
      if (!mounted) return;
      var replace = false;
      if (existing != null && existing['status'] == 'READY') {
        final choice = await askOldOrNew(context, existing);
        if (choice == null || !mounted) return;
        if (choice == DeckChoice.useOld) {
          await adoptAndOpen(
              context, ref, existing['presentation_id'] as int);
          return;
        }
        replace = true;
      }
      final result = await api.uploadPresentationDeck(
        grade: _grade,
        subject: subject,
        chapterName: chapter,
        fileBytes: bytes,
        filename: _picked!.name,
        replace: replace,
      );
      final id = result['presentation_id'] as int;
      ref.invalidate(presentationListProvider);
      ref.invalidate(presentationLibraryProvider);
      if (!mounted) return;
      context.go('${RouteNames.teacherDashboard}/presentations/$id');
    } on DioException catch (e) {
      final body = e.response?.data;
      String msg;
      if (body is Map && body['detail'] is String) {
        msg = body['detail'] as String;
      } else if (body is Map && body['detail'] is List) {
        msg = (body['detail'] as List)
            .map((it) => (it is Map && it['msg'] is String) ? it['msg'] : '')
            .where((s) => (s as String).isNotEmpty)
            .join('\n');
        if (msg.isEmpty) {
          msg = apiErrorMessage(e);
        }
      } else {
        msg = apiErrorMessage(e);
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(msg), backgroundColor: AppColors.error),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Upload failed: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error),
      );
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pickedLabel = _picked?.name ?? 'Tap to pick a .pptx file';
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: AppColors.primary.withValues(alpha: 0.06),
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.divider),
          ),
          child: Row(
            children: [
              Icon(Icons.slideshow_outlined,
                  color: AppColors.primary, size: 20),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Teach your own slides as-is. We split the deck into periods '
                  'of $_slidesPerPeriod slides each — no AI rewriting.',
                  style: GoogleFonts.poppins(
                    fontSize: 11.5, color: AppColors.textSecondary,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        DropdownButtonFormField<int>(
          initialValue: _grade,
          decoration: const InputDecoration(
            labelText: 'Grade',
            prefixIcon: Icon(Icons.school_outlined),
          ),
          items: const [
            DropdownMenuItem(value: 8, child: Text('Grade 8')),
            DropdownMenuItem(value: 9, child: Text('Grade 9')),
            DropdownMenuItem(value: 10, child: Text('Grade 10')),
          ],
          onChanged: _submitting
              ? null
              : (v) => setState(() {
                    _grade = v ?? _grade;
                    _subject = subjectForGrade(
                        ref.read(schoolSubjectsProvider), _subject, _grade);
                  }),
        ),
        const SizedBox(height: 14),
        DropdownButtonFormField<String>(
          key: ValueKey('subject-$_grade'),
          initialValue: _subject,
          isExpanded: true,
          decoration: const InputDecoration(
            labelText: 'Subject',
            prefixIcon: Icon(Icons.menu_book_outlined),
          ),
          items: [
            for (final s in pickableSubjects(
                subjectNames(ref.watch(schoolSubjectsProvider), grade: _grade),
                keep: _subject))
              DropdownMenuItem(
                  value: s, child: Text(s, overflow: TextOverflow.ellipsis)),
          ],
          onChanged:
              _submitting ? null : (v) => setState(() => _subject = v),
        ),
        const SizedBox(height: 14),
        TextField(
          controller: _chapterCtrl,
          inputFormatters: const [CodePointLimit(300)],
          buildCounter: codePointCounter(() => _chapterCtrl.text, 300),
          enabled: !_submitting,
          decoration: const InputDecoration(
            labelText: 'Chapter / topic name',
            hintText: 'e.g. Photosynthesis',
            prefixIcon: Icon(Icons.bookmark_border),
          ),
        ),
        const SizedBox(height: 20),
        InkWell(
          onTap: _submitting ? null : _pickDeck,
          borderRadius: BorderRadius.circular(12),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 18),
            decoration: BoxDecoration(
              color: _picked == null
                  ? AppColors.iconContainer
                  : AppColors.primary.withValues(alpha: 0.08),
              borderRadius: BorderRadius.circular(12),
              border: Border.all(
                color: _picked == null ? AppColors.divider : AppColors.primary,
              ),
            ),
            child: Row(
              children: [
                Icon(
                  _picked == null
                      ? Icons.upload_file_outlined
                      : Icons.check_circle_outline,
                  color:
                      _picked == null ? AppColors.textMuted : AppColors.primary,
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    pickedLabel,
                    style: GoogleFonts.poppins(
                      fontSize: 13,
                      color: _picked == null
                          ? AppColors.textSecondary
                          : AppColors.primary,
                      fontWeight: FontWeight.w600,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (_picked != null)
                  IconButton(
                    tooltip: 'Remove file',
                    icon: const Icon(Icons.close, size: 18),
                    onPressed: _submitting
                        ? null
                        : () => setState(() => _picked = null),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 24),
        FilledButton(
          onPressed: _submitting ? null : _submit,
          style: FilledButton.styleFrom(
            backgroundColor: AppColors.accent,
            minimumSize: const Size(double.infinity, 50),
          ),
          child: _submitting
              ? const SizedBox(
                  height: 20, width: 20,
                  child: CircularProgressIndicator(
                      strokeWidth: 2, color: Colors.white),
                )
              : Text(
                  'Upload & Use',
                  style: GoogleFonts.poppins(
                    fontSize: 14, fontWeight: FontWeight.w700,
                  ),
                ),
        ),
        const SizedBox(height: 10),
        Text(
          'Using Google Slides? Open it, then File → Download → '
          'Microsoft PowerPoint (.pptx) and upload that file here.',
          style: GoogleFonts.poppins(
            fontSize: 11, color: AppColors.textMuted,
          ),
        ),
      ],
    );
  }
}
