import 'dart:async';

import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/utils/marks.dart';
import '../../../core/providers/school_grades_provider.dart';
import '../../../core/api/api_client.dart';
import '../../../core/models/test.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../../../core/utils/responsive.dart';
import '../providers/teacher_provider.dart';
import '../providers/database_provider.dart';
import '../widgets/teacher_scaffold.dart';
import 'test_detail_screen.dart';
import '../../../core/widgets/school_logo.dart';
import '../../../core/utils/api_error.dart';
import 'package:mindforge/core/utils/text_limit.dart';
import '../../../core/widgets/squash_switch.dart';
import '../../../core/widgets/hold_to_confirm_button.dart';
import '../../../core/providers/school_subjects_provider.dart';

class TeacherTestScreen extends ConsumerStatefulWidget {
  /// Opens on Offline Tests, for the link from Enter Offline Marks.
  final bool startOnOffline;
  const TeacherTestScreen({super.key, this.startOnOffline = false});

  @override
  ConsumerState<TeacherTestScreen> createState() => _TeacherTestScreenState();
}

class _TeacherTestScreenState extends ConsumerState<TeacherTestScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(
        length: 2, vsync: this, initialIndex: widget.startOnOffline ? 1 : 0);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return TeacherScaffold(
      appBar: AppBar(
        title: const Text('Tests'),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: Container(
              width: 32, height: 32,
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(6)),
              padding: const EdgeInsets.all(3),
              child: SchoolLogo(fit: BoxFit.contain),
            ),
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          labelColor: Colors.white,
          unselectedLabelColor: Colors.white60,
          indicatorColor: AppColors.accent,
          tabs: const [
            Tab(text: 'Online Tests'),
            Tab(text: 'Offline Tests'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabController,
        children: const [
          _TestsTab(testType: 'online'),
          _TestsTab(testType: 'offline'),
        ],
      ),
    );
  }
}

class _TestsTab extends ConsumerStatefulWidget {
  final String testType;
  const _TestsTab({required this.testType});

  @override
  ConsumerState<_TestsTab> createState() => _TestsTabState();
}

class _TestsTabState extends ConsumerState<_TestsTab> {
  bool _showGenerator = false;
  int _limit = 20; // Load More tracks how many tests to fetch

  // Generation form state
  final _titleCtrl = TextEditingController();
  // Offline only: the teacher's own instructions for the AI (kinds of
  // questions, marks, topics); they win over the counts below.
  final _instructionsCtrl = TextEditingController();
  int? _selectedGrade;
  String? _selectedSubject;
  String? _selectedChapter;
  int _mcqCount = 0;
  int _fillBlankCount = 0;
  int _trueFalseCount = 0;
  int _matchFollowingCount = 0;
  int _vsaCount = 0;
  int _shortAnswerCount = 0;
  int _longAnswerCount = 0;
  int _diagramCount = 0;
  bool _includeNumericals = false;
  // 'database' | 'upload' | 'none'
  String _sourceMode = 'database';
  PlatformFile? _uploadedChapter;
  bool _useDatabase = true;
  int _srcPctP = 20;
  int _srcPctE = 20;
  int _srcPctNP = 20;
  int _srcPctNE = 20;
  // The server's limit for one test: more than this can take the AI longer
  // than anyone can wait.
  static const _maxQuestions = 40;
  int get _questionCount => _mcqCount + _fillBlankCount + _trueFalseCount +
      _matchFollowingCount + _vsaCount + _shortAnswerCount +
      _longAnswerCount + _diagramCount;

  int get _srcPctAI => (100 - _srcPctP - _srcPctE - _srcPctNP - _srcPctNE).clamp(0, 100);
  int _timeLimitMinutes = 0;
  bool _isGenerating = false;

  // While any auto-quiz is still being generated, poll the list so its tile
  // flips from "Generating…" to ready/failed without a manual pull-to-refresh.
  Timer? _pollTimer;

  @override
  void dispose() {
    _pollTimer?.cancel();
    _titleCtrl.dispose();
    _instructionsCtrl.dispose();
    super.dispose();
  }

  /// Start polling when something is generating; stop once nothing is.
  void _syncPolling(bool anyGenerating) {
    if (anyGenerating) {
      _pollTimer ??= Timer.periodic(const Duration(seconds: 4), (_) {
        if (mounted) ref.invalidate(teacherTestsProvider((null, _limit)));
      });
    } else {
      _pollTimer?.cancel();
      _pollTimer = null;
    }
  }

  @override
  Widget build(BuildContext context) {
    final testsAsync = ref.watch(teacherTestsProvider((null, _limit)));

    return RefreshIndicator(
      onRefresh: () async {
        setState(() => _limit = 20);
        ref.invalidate(teacherTestsProvider((null, _limit)));
        // Await the refetch so the pull-down spinner stays up until the new
        // list is in — otherwise it snaps away before anything has changed
        // and the refresh reads as a no-op.
        await ref
            .read(teacherTestsProvider((null, _limit)).future)
            .catchError((_) => <TestModel>[]);
      },
      child: SingleChildScrollView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(context).padding.bottom + 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // ── Generator panel toggle ─────────────────────────────────────
          ElevatedButton.icon(
            icon: Icon(_showGenerator ? Icons.close : Icons.auto_awesome),
            label: Text(_showGenerator
                ? 'Close Generator'
                : 'Generate ${widget.testType == "online" ? "Online" : "Offline"} Test'),
            onPressed: () =>
                setState(() => _showGenerator = !_showGenerator),
          ),

          if (_showGenerator) ...[
            const SizedBox(height: 16),
            _buildGeneratorForm(),
          ],

          const SizedBox(height: 24),

          Text(
            'Existing ${widget.testType == "online" ? "Online" : "Offline"} Tests',
            style: Theme.of(context).textTheme.headlineSmall,
          ),
          const SizedBox(height: 8),

          // ── Tests list ───────────────────────────────────────────────────
          testsAsync.when(
            loading: () => const ShimmerCards(count: 5, cardHeight: 72),
            error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(teacherTestsProvider((null, _limit)))),

            data: (tests) {
              final filtered = tests
                  .where((t) => t.testType == widget.testType)
                  .toList();
              // Keep polling alive while any quiz is still generating.
              final anyGenerating = filtered.any((t) => t.isGenerating);
              WidgetsBinding.instance.addPostFrameCallback(
                  (_) => _syncPolling(anyGenerating));
              if (filtered.isEmpty) {
                return const Padding(
                  padding: EdgeInsets.all(32),
                  child: Center(child: Text('No tests generated yet.')),
                );
              }
              final hasMore = tests.length >= _limit;
              return Column(
                children: [
                  ...filtered.map((t) => _TestTile(key: ValueKey(t.id), test: t)),
                  if (hasMore)
                    Padding(
                      padding: const EdgeInsets.only(top: 8, bottom: 4),
                      child: OutlinedButton.icon(
                        icon: const Icon(Icons.expand_more),
                        label: const Text('Load More'),
                        onPressed: () => setState(() => _limit += 20),
                      ),
                    ),
                ],
              );
            },
          ),
        ],
      ),
      ),
    );
  }

  Widget _buildGeneratorForm() {
    final canAdd = _questionCount < _maxQuestions;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: mindForgeCardDecoration(
          color: AppColors.primary.withValues(alpha: 0.04)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('AI Test Generator',
              style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    color: AppColors.primary,
                  )),
          const SizedBox(height: 12),

          // The server stores at most 300 characters (and checks it before
          // the AI call); the title also names the chapter by default.
          TextField(controller: _titleCtrl,
              maxLength: 300,
              inputFormatters: const [CodePointLimit(300)],
              buildCounter: codePointCounter(() => _titleCtrl.text, 300),
              decoration: const InputDecoration(labelText: 'Test Title')),
          const SizedBox(height: 8),

          Row(children: [
            Expanded(
              child: DropdownButtonFormField<int>(
                initialValue: _selectedGrade,
                decoration: const InputDecoration(labelText: 'Grade'),
                hint: const Text('Select Grade'),
                items: pickableGrades(ref.watch(schoolGradesProvider), keep: _selectedGrade)
                    .map((g) => DropdownMenuItem(
                          value: g,
                          child: Text('Grade $g'),
                        ))
                    .toList(),
                onChanged: (v) => setState(() {
                  _selectedGrade = v;
                  _selectedSubject = subjectForGrade(
                      ref.read(schoolSubjectsProvider), _selectedSubject, v);
                  _selectedChapter = null; // reset chapter when grade changes
                }),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: DropdownButtonFormField<String>(
                initialValue: _selectedSubject,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Subject'),
                hint: const Text('Select Subject'),
                items: pickableSubjects(
                        subjectNames(ref.watch(schoolSubjectsProvider), grade: _selectedGrade),
                        keep: _selectedSubject)
                    .map((s) => DropdownMenuItem(
                          value: s,
                          child: Text(s, overflow: TextOverflow.ellipsis),
                        ))
                    .toList(),
                onChanged: (v) => setState(() {
                  _selectedSubject = v;
                  _selectedChapter = null; // reset chapter when subject changes
                }),
              ),
            ),
          ]),
          const SizedBox(height: 12),

          // ── Chapter picker — only shown when using the knowledge base ──
          if (_sourceMode == 'database') ...[
            if (_selectedGrade != null && _selectedSubject != null)
              _ChapterPicker(
                grade: _selectedGrade!,
                subject: _selectedSubject!,
                value: _selectedChapter,
                onChanged: (v) => setState(() => _selectedChapter = v),
              )
            else
              const InputDecorator(
                decoration: InputDecoration(
                  labelText: 'Chapter',
                  border: OutlineInputBorder(),
                ),
                child: Text(
                  'Select Grade and Subject first',
                  style: TextStyle(color: AppColors.textMuted, fontSize: 13),
                ),
              ),
            const SizedBox(height: 12),
          ],

          // Question type counts
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Question Types',
                  style: Theme.of(context).textTheme.titleSmall),
              Text(
                canAdd
                    ? '$_questionCount of $_maxQuestions'
                    : '$_maxQuestions is the most per test',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: canAdd ? AppColors.textMuted : AppColors.warning,
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          _CountRow(label: 'MCQ (1 mark)', value: _mcqCount, canAdd: canAdd,
              onChanged: (v) => setState(() => _mcqCount = v)),
          _CountRow(label: 'True/False (1 mark)', value: _trueFalseCount, canAdd: canAdd,
              onChanged: (v) => setState(() => _trueFalseCount = v)),
          _CountRow(label: 'Fill in the Blank (1 mark)', value: _fillBlankCount, canAdd: canAdd,
              onChanged: (v) => setState(() => _fillBlankCount = v)),
          _CountRow(label: 'VSA / One Word (1 mark)', value: _vsaCount, canAdd: canAdd,
              onChanged: (v) => setState(() => _vsaCount = v)),

          // Paper only: an online test can't show or mark these (matching
          // was offered online and scored 0 even when answered right).
          if (widget.testType == 'offline') ...[
            _CountRow(label: 'Match the Following (1 mark/pair)', value: _matchFollowingCount, canAdd: canAdd,
                onChanged: (v) => setState(() => _matchFollowingCount = v)),
            // The count is what a student attempts; the paper adds spares
            // ("attempt any 3 of 4" / "any 3 of 5").
            _CountRow(label: 'Short Answer (3 marks, +1 choice)', value: _shortAnswerCount, canAdd: canAdd,
                onChanged: (v) => setState(() => _shortAnswerCount = v)),
            _CountRow(label: 'Long Answer (5 marks, +2 choice)', value: _longAnswerCount, canAdd: canAdd,
                onChanged: (v) => setState(() => _longAnswerCount = v)),
            _CountRow(label: 'Diagram Based (5 marks)', value: _diagramCount, canAdd: canAdd,
                onChanged: (v) => setState(() => _diagramCount = v)),
          ],

          if (widget.testType == 'offline') ...[
            const SizedBox(height: 8),
            TextField(
              controller: _instructionsCtrl,
              minLines: 3,
              maxLines: 6,
              maxLength: 1500,
              // The counter is letters; the server counts code points (a
              // Hindi letter is up to four) and allows 6,000.
              inputFormatters: [
                TextInputFormatter.withFunction(
                    (old, next) => next.text.runes.length > 6000 ? old : next),
              ],
              onChanged: (_) => setState(() {}),
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                labelText: 'Special instructions for the AI (optional)',
                hintText: 'e.g. 10 MCQs, 4 long answers of 6 marks each, '
                    'focus on numericals, include a case study…',
                helperText: 'Your instructions win over the counts above.',
                helperMaxLines: 2,
                alignLabelWithHint: true,
                border: OutlineInputBorder(),
              ),
            ),
          ],

          // Its own Material, or the card's color hides the tap ripple.
          Material(
            type: MaterialType.transparency,
            child: SquashSwitchListTile(
              value: _includeNumericals,
              title: const Text('Include Numericals'),
              onChanged: (v) => setState(() => _includeNumericals = v),
              contentPadding: EdgeInsets.zero,
            ),
          ),
          _buildSourceModePicker(),

          const SizedBox(height: 8),
          if (widget.testType == 'online')
            Builder(builder: (context) {
              final qCount = _questionCount;
              final mins = (qCount / 2).ceil();
              return Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: AppColors.info.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.timer_outlined, size: 16, color: AppColors.info),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Time limit: 30 sec per question'
                        ' ($qCount questions = $mins min)',
                        style: const TextStyle(fontSize: 12, color: AppColors.info),
                      ),
                    ),
                  ],
                ),
              );
            })
          else
            Row(children: [
              const Text('Time limit: '),
              Expanded(
                child: Slider(
                  value: _timeLimitMinutes.toDouble(),
                  min: 0,
                  max: 180,
                  divisions: 36,
                  label: _timeLimitMinutes == 0 ? 'Not set' : '$_timeLimitMinutes min',
                  onChanged: (v) =>
                      setState(() => _timeLimitMinutes = v.round()),
                ),
              ),
              Text(_timeLimitMinutes == 0 ? '—' : '$_timeLimitMinutes min'),
            ]),

          const SizedBox(height: 12),

          // ── Total marks display ──────────────────────────────────────
          Builder(builder: (_) {
            final total = _mcqCount * 1 +
                _trueFalseCount * 1 +
                _fillBlankCount * 1 +
                _matchFollowingCount * 1 +
                _vsaCount * 1 +
                _shortAnswerCount * 3 +
                _longAnswerCount * 5 +
                _diagramCount * 5 +
                (_includeNumericals ? 4 : 0); // 2 numericals × 2 marks
            return Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              decoration: BoxDecoration(
                color: AppColors.primary.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: AppColors.primary.withValues(alpha: 0.2)),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Flexible(
                    child: Text(
                      _instructionsCtrl.text.trim().isNotEmpty
                          ? 'Total Marks (your instructions may change it)'
                          : 'Total Marks',
                      style: TextStyle(
                        fontWeight: FontWeight.w600,
                        fontSize: R.fs(context, 14, min: 12, max: 16),
                        color: AppColors.primary,
                      ),
                    ),
                  ),
                  Text(
                    '$total marks',
                    style: TextStyle(
                      fontWeight: FontWeight.w800,
                      fontSize: R.fs(context, 16, min: 13, max: 18),
                      color: AppColors.primary,
                    ),
                  ),
                ],
              ),
            );
          }),

          const SizedBox(height: 12),
          ElevatedButton.icon(
            icon: _isGenerating
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(
                        strokeWidth: 2, color: Colors.white))
                : const Icon(Icons.auto_awesome),
            label: Text(_isGenerating ? 'Generating...' : 'Generate Test'),
            onPressed: _isGenerating ? null : _generateTest,
          ),
        ],
      ),
    );
  }

  Widget _buildSourceModePicker() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Source Material', style: Theme.of(context).textTheme.titleSmall),
        const SizedBox(height: 8),

        // ── 3 option cards ────────────────────────────────────────────────────
        _SourceOptionCard(
          value: 'database',
          groupValue: _sourceMode,
          icon: Icons.storage_rounded,
          title: 'Knowledge Base',
          subtitle: 'Use your uploaded chapter PDFs, old tests & syllabus',
          onTap: () => setState(() {
            _sourceMode = 'database';
            _useDatabase = true;
            _uploadedChapter = null;
          }),
        ),
        const SizedBox(height: 6),
        _SourceOptionCard(
          value: 'upload',
          groupValue: _sourceMode,
          icon: Icons.upload_file_rounded,
          title: 'Upload Chapter',
          subtitle: 'Pick a PDF or image — test generated from that file only',
          onTap: () => setState(() {
            _sourceMode = 'upload';
            _useDatabase = false;
            _selectedChapter = null;
          }),
        ),
        const SizedBox(height: 6),
        _SourceOptionCard(
          value: 'none',
          groupValue: _sourceMode,
          icon: Icons.auto_awesome_outlined,
          title: 'AI Only',
          subtitle: 'No source material — fully AI-generated questions',
          onTap: () => setState(() {
            _sourceMode = 'none';
            _useDatabase = false;
            _uploadedChapter = null;
          }),
        ),

        // ── Upload picker (shown when 'upload' selected) ───────────────────
        if (_sourceMode == 'upload') ...[
          const SizedBox(height: 10),
          _buildUploadPicker(),
        ],

        // ── Source distribution (shown when 'database' selected) ──────────
        if (_sourceMode == 'database') ...[
          const SizedBox(height: 10),
          _buildSourceDistribution(),
        ],
      ],
    );
  }

  Future<void> _pickChapterFile() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'jpg', 'jpeg', 'png'],
      allowMultiple: false,
      withData: true,
    );
    if (result == null || result.files.isEmpty) return;
    setState(() => _uploadedChapter = result.files.first);
  }

  Widget _buildUploadPicker() {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.accent.withValues(alpha: 0.06),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.accent.withValues(alpha: 0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (_uploadedChapter == null)
            OutlinedButton.icon(
              icon: const Icon(Icons.attach_file, size: 18),
              label: const Text('Pick PDF / Image'),
              style: OutlinedButton.styleFrom(
                foregroundColor: AppColors.accent,
                side: BorderSide(color: AppColors.accent.withValues(alpha: 0.5)),
              ),
              onPressed: _pickChapterFile,
            )
          else
            Row(
              children: [
                      Icon(Icons.picture_as_pdf, size: 18, color: AppColors.accent),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    _uploadedChapter!.name,
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                TextButton(
                  onPressed: _pickChapterFile,
                  style: TextButton.styleFrom(
                    foregroundColor: AppColors.primary,
                    padding: const EdgeInsets.symmetric(horizontal: 8),
                    minimumSize: Size.zero,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                  ),
                  child: const Text('Change', style: TextStyle(fontSize: 12)),
                ),
                IconButton(
                  tooltip: 'Remove chapter',
                  icon: const Icon(Icons.close, size: 16, color: AppColors.error),
                  onPressed: () => setState(() => _uploadedChapter = null),
                  padding: EdgeInsets.zero,
                  constraints: const BoxConstraints(),
                ),
              ],
            ),
          if (_uploadedChapter == null)
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text(
                'Supported: PDF, JPG, PNG',
                style: TextStyle(fontSize: 11, color: AppColors.textMuted),
                textAlign: TextAlign.center,
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildSourceDistribution() {
    final remaining = _srcPctAI;
    final overLimit = (_srcPctP + _srcPctE + _srcPctNP + _srcPctNE) > 100;

    return Container(
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
      decoration: BoxDecoration(
        color: AppColors.primary.withValues(alpha: 0.04),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.primary.withValues(alpha: 0.18)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
                    Icon(Icons.pie_chart_outline, size: 15, color: AppColors.primary),
              const SizedBox(width: 6),
              Text(
                'Source Distribution',
                style: TextStyle(
                  fontWeight: FontWeight.w700,
                  fontSize: 13,
                  color: AppColors.primary,
                ),
              ),
              const Spacer(),
              if (overLimit)
                const Text('Over 100%!',
                    style: TextStyle(color: Colors.red, fontSize: 11, fontWeight: FontWeight.w600))
              else
                Text('Total: 100%',
                    style: TextStyle(color: Colors.green.shade700, fontSize: 11, fontWeight: FontWeight.w600)),
            ],
          ),
          const SizedBox(height: 8),
          _SrcSlider(
            label: '[P]', sublabel: 'Exact — past test paper',
            color: const Color(0xFF1565C0),
            value: _srcPctP,
            max: (100 - _srcPctE - _srcPctNP - _srcPctNE).clamp(0, 100),
            onChanged: (v) => setState(() => _srcPctP = v),
          ),
          _SrcSlider(
            label: '[E]', sublabel: 'Exact — back exercise',
            color: const Color(0xFF2E7D32),
            value: _srcPctE,
            max: (100 - _srcPctP - _srcPctNP - _srcPctNE).clamp(0, 100),
            onChanged: (v) => setState(() => _srcPctE = v),
          ),
          _SrcSlider(
            label: '[~P]', sublabel: 'AI-style of past paper',
            color: const Color(0xFF1976D2),
            value: _srcPctNP,
            max: (100 - _srcPctP - _srcPctE - _srcPctNE).clamp(0, 100),
            onChanged: (v) => setState(() => _srcPctNP = v),
          ),
          _SrcSlider(
            label: '[~E]', sublabel: 'AI-style of exercise',
            color: const Color(0xFF388E3C),
            value: _srcPctNE,
            max: (100 - _srcPctP - _srcPctE - _srcPctNP).clamp(0, 100),
            onChanged: (v) => setState(() => _srcPctNE = v),
          ),
          // AI remainder — read-only
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Row(
              children: [
                Container(
                  width: 36,
                  alignment: Alignment.center,
                  child: const Text(
                    '[AI]',
                    style: TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: 11,
                        color: Color(0xFF6A1B9A)),
                  ),
                ),
                const SizedBox(width: 6),
                const Expanded(
                  child: Text(
                    'Fully AI-generated',
                    style: TextStyle(fontSize: 11, color: AppColors.textSecondary),
                  ),
                ),
                Text(
                  '$remaining%',
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 12,
                    color: overLimit ? Colors.red : const Color(0xFF6A1B9A),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _generateTest() async {
    if (_isGenerating) return;
    if (_titleCtrl.text.isEmpty || _selectedGrade == null || _selectedSubject == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please fill in title, grade, and subject.')),
      );
      return;
    }
    if (_sourceMode == 'database' && _selectedChapter == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please select a chapter from the knowledge base.')),
      );
      return;
    }
    if (_sourceMode == 'upload' && _uploadedChapter == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please pick a chapter file to upload.')),
      );
      return;
    }

    setState(() => _isGenerating = true);
    final api = ref.read(apiClientProvider);

    final formData = FormData();
    formData.fields.addAll([
      MapEntry('title', _titleCtrl.text),
      MapEntry('grade', _selectedGrade!.toString()),
      MapEntry('subject', _selectedSubject!),
      MapEntry('chapter', _sourceMode == 'database'
          ? _selectedChapter!
          : _sourceMode == 'upload'
              ? (_uploadedChapter?.name.replaceAll(RegExp(r'\.[^.]+$'), '') ?? _titleCtrl.text)
              : _titleCtrl.text),
      MapEntry('test_type', widget.testType),
      MapEntry('mcq_count', _mcqCount.toString()),
      MapEntry('fill_blank_count', _fillBlankCount.toString()),
      MapEntry('true_false_count', _trueFalseCount.toString()),
      MapEntry('match_following_count', _matchFollowingCount.toString()),
      MapEntry('vsa_count', _vsaCount.toString()),
      MapEntry('short_answer_count', _shortAnswerCount.toString()),
      MapEntry('long_answer_count', _longAnswerCount.toString()),
      MapEntry('diagram_count', _diagramCount.toString()),
      MapEntry('include_numericals', _includeNumericals.toString()),
      MapEntry('use_database', _useDatabase.toString()),
      MapEntry('src_pct_p', _srcPctP.toString()),
      MapEntry('src_pct_e', _srcPctE.toString()),
      MapEntry('src_pct_np', _srcPctNP.toString()),
      MapEntry('src_pct_ne', _srcPctNE.toString()),
      MapEntry('src_pct_ai', _srcPctAI.toString()),
      MapEntry('time_limit_minutes', _timeLimitMinutes.toString()),
      if (widget.testType == 'offline')
        MapEntry('instructions', _instructionsCtrl.text.trim()),
    ]);

    try {
      // Attach uploaded chapter file if in upload mode
      if (_sourceMode == 'upload' && _uploadedChapter != null) {
        final f = _uploadedChapter!;
        final MultipartFile mf;
        if (f.bytes != null) {
          mf = MultipartFile.fromBytes(f.bytes!, filename: f.name);
        } else if (!kIsWeb && f.path != null) {
          mf = await MultipartFile.fromFile(f.path!, filename: f.name);
        } else {
          throw Exception('Could not read file bytes. Please pick the file again.');
        }
        formData.files.add(MapEntry('source_files', mf));
      }
      final result = await api.generateTest(formData);
      ref.invalidate(teacherTestsProvider);
      ref.invalidate(teacherOfflineTestsProvider);
      final generatedTest = TestModel.fromJson(result);
      setState(() {
        _isGenerating = false;
        _showGenerator = false;
        _selectedChapter = null;
      });
      if (mounted) {
        // Navigate to detail screen immediately after generation
        await Navigator.push(
          context,
          MaterialPageRoute(
              builder: (_) => TestDetailScreen(test: generatedTest)),
        );
      }
    } catch (e) {
      setState(() => _isGenerating = false);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
              content: Text('Generation failed: ${apiErrorMessage(e)}'),
              backgroundColor: AppColors.error),
        );
      }
    }
  }
}

// ─── Chapter picker that loads from the knowledge base ────────────────────────

class _ChapterPicker extends ConsumerWidget {
  final int grade;
  final String subject;
  final String? value;
  final ValueChanged<String?> onChanged;

  const _ChapterPicker({
    required this.grade,
    required this.subject,
    required this.value,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final chaptersAsync = ref.watch(chapterNamesProvider((grade, subject)));

    return chaptersAsync.when(
      loading: () => const InputDecorator(
        decoration: InputDecoration(labelText: 'Chapter', border: OutlineInputBorder()),
        child: SizedBox(
          height: 20,
          child: LinearProgressIndicator(),
        ),
      ),
      error: (_, __) => TextField(
        inputFormatters: const [CodePointLimit(200)],
        decoration: const InputDecoration(labelText: 'Chapter / Topic'),
        onChanged: (v) => onChanged(v.isEmpty ? null : v),
      ),
      data: (chapters) {
        if (chapters.isEmpty) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              InputDecorator(
                decoration: const InputDecoration(
                  labelText: 'Chapter',
                  border: OutlineInputBorder(),
                  suffixIcon: Icon(Icons.warning_amber_rounded,
                      color: AppColors.warning, size: 20),
                ),
                child: Text(
                  'No chapters in database for $subject Grade $grade',
                  style: const TextStyle(color: AppColors.textMuted, fontSize: 13),
                ),
              ),
              const SizedBox(height: 4),
              const Text(
                'Upload chapter PDFs or a syllabus PDF in the Database tab first.',
                style: TextStyle(fontSize: 11, color: AppColors.warning),
              ),
            ],
          );
        }

        // Ensure current value is still valid (e.g. after grade/subject change)
        final validValue = chapters.any((c) => c.name == value) ? value : null;
        if (validValue != value) {
          WidgetsBinding.instance.addPostFrameCallback((_) => onChanged(validValue));
        }

        return DropdownButtonFormField<String>(
          initialValue: validValue,
          isExpanded: true,
          decoration: const InputDecoration(
            labelText: 'Chapter',
            border: OutlineInputBorder(),
          ),
          hint: const Text('Select Chapter'),
          items: chapters.map((c) {
            return DropdownMenuItem<String>(
              value: c.name,
              child: Row(
                children: [
                  Icon(
                    c.hasPdf ? Icons.picture_as_pdf : Icons.list_alt_outlined,
                    size: 15,
                    color: c.hasPdf ? AppColors.accent : AppColors.textMuted,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(c.name, overflow: TextOverflow.ellipsis),
                  ),
                ],
              ),
            );
          }).toList(),
          onChanged: onChanged,
        );
      },
    );
  }
}

class _CountRow extends StatelessWidget {
  final String label;
  final int value;
  // False once the test has as many questions as allowed.
  final bool canAdd;
  final void Function(int) onChanged;

  const _CountRow({
    required this.label,
    required this.value,
    required this.canAdd,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Expanded(
              child: Text(label,
                  style: TextStyle(fontSize: R.fs(context, 13, min: 11, max: 15)),
                  overflow: TextOverflow.ellipsis)),
          IconButton(
            tooltip: 'Fewer',
            icon: const Icon(Icons.remove_circle_outline, size: 20),
            onPressed: value > 0 ? () => onChanged(value - 1) : null,
            padding: EdgeInsets.zero,
            constraints: const BoxConstraints(),
          ),
          SizedBox(
            width: 32,
            child: Text(
              '$value',
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
          ),
          IconButton(
            tooltip: 'More',
            icon: const Icon(Icons.add_circle_outline, size: 20),
            onPressed: canAdd ? () => onChanged(value + 1) : null,
            padding: EdgeInsets.zero,
            constraints: const BoxConstraints(),
          ),
        ],
      ),
    );
  }
}

// ─── Source mode option card ──────────────────────────────────────────────────

class _SourceOptionCard extends StatelessWidget {
  final String value;
  final String groupValue;
  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  const _SourceOptionCard({
    required this.value,
    required this.groupValue,
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final selected = value == groupValue;
    final color = selected ? AppColors.primary : AppColors.textSecondary;
    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(
          color: selected
              ? AppColors.primary.withValues(alpha: 0.07)
              : Colors.grey.withValues(alpha: 0.04),
          borderRadius: BorderRadius.circular(10),
          border: Border.all(
            color: selected
                ? AppColors.primary.withValues(alpha: 0.4)
                : Colors.grey.withValues(alpha: 0.18),
            width: selected ? 1.5 : 1,
          ),
        ),
        child: Row(
          children: [
            Icon(icon, size: 20, color: color),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title,
                      style: TextStyle(
                          fontWeight: FontWeight.w600,
                          fontSize: 13,
                          color: color)),
                  Text(subtitle,
                      style: const TextStyle(
                          fontSize: 11, color: AppColors.textMuted)),
                ],
              ),
            ),
            // Visual-only indicator — the whole card is the tap target
            // (GestureDetector above), so a plain icon avoids the deprecated
            // Radio.groupValue/onChanged API.
            Icon(
              selected
                  ? Icons.radio_button_checked
                  : Icons.radio_button_unchecked,
              size: 20,
              color: selected ? AppColors.primary : AppColors.textMuted,
            ),
          ],
        ),
      ),
    );
  }
}

// ─── Source distribution slider row ──────────────────────────────────────────

class _SrcSlider extends StatelessWidget {
  final String label;
  final String sublabel;
  final Color color;
  final int value;
  final int max;
  final void Function(int) onChanged;

  const _SrcSlider({
    required this.label,
    required this.sublabel,
    required this.color,
    required this.value,
    required this.max,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        children: [
          SizedBox(
            width: 36,
            child: Text(
              label,
              style: TextStyle(
                  fontWeight: FontWeight.w700, fontSize: 11, color: color),
            ),
          ),
          const SizedBox(width: 4),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(sublabel,
                    style: const TextStyle(fontSize: 10, color: Colors.black54)),
                SliderTheme(
                  data: SliderThemeData(
                    trackHeight: 3,
                    activeTrackColor: color,
                    inactiveTrackColor: color.withValues(alpha: 0.18),
                    thumbColor: color,
                  ),
                  child: Slider(
                    value: value.toDouble(),
                    min: 0,
                    max: max.toDouble().clamp(0, 100),
                    divisions: max > 0 ? (max ~/ 5).clamp(1, 20) : 1,
                    onChanged: max > 0 ? (v) => onChanged((v / 5).round() * 5) : null,
                  ),
                ),
              ],
            ),
          ),
          SizedBox(
            width: 36,
            child: Text(
              '$value%',
              textAlign: TextAlign.right,
              style: TextStyle(
                  fontWeight: FontWeight.w700, fontSize: 12, color: color),
            ),
          ),
        ],
      ),
    );
  }
}

class _TestTile extends ConsumerStatefulWidget {
  final TestModel test;
  const _TestTile({super.key, required this.test});

  @override
  ConsumerState<_TestTile> createState() => _TestTileState();
}

class _TestTileState extends ConsumerState<_TestTile> {
  bool _publishing = false;
  bool _deleting = false;
  bool _retrying = false;

  @override
  void didUpdateWidget(covariant _TestTile oldWidget) {
    super.didUpdateWidget(oldWidget);
    // The tile is keyed by test id, so this State outlives a retry. Once the
    // refetched row arrives the spinner has done its job — without this, a
    // retry that fails again leaves the spinner where Retry should be.
    if (_retrying && !identical(oldWidget.test, widget.test)) {
      _retrying = false;
    }
  }

  Future<void> _retryGeneration() async {
    if (_retrying) return;
    setState(() => _retrying = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.retryAutoQuiz(widget.test.id);
      // The row flips back to "generating"; invalidating refetches the list
      // and the tab's poll resumes. didUpdateWidget clears _retrying when the
      // new row lands.
      if (mounted) {
        ref.invalidate(teacherTestsProvider);
        ref.invalidate(teacherOfflineTestsProvider);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Error: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error),
        );
        setState(() => _retrying = false);
      }
    }
  }

  Future<void> _togglePublish() async {
    if (_publishing) return;
    if (widget.test.isPublished) {
      final confirm = await showDialog<bool>(
        context: context,
      useRootNavigator: false,
        builder: (_) => AlertDialog(
          title: const Text('Unpublish Test?'),
          content: const Text(
            'Students will no longer be able to see this test. Are you sure?',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.error),
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Unpublish'),
            ),
          ],
        ),
      );
      if (confirm != true) return;
    }

    setState(() => _publishing = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.publishTest(widget.test.id, publish: !widget.test.isPublished);
      ref.invalidate(teacherTestsProvider);
      ref.invalidate(teacherOfflineTestsProvider);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Error: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error),
        );
      }
    } finally {
      if (mounted) setState(() => _publishing = false);
    }
  }

  Future<void> _deleteTest() async {
    if (_deleting) return;
    final confirm = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Delete Test?'),
        content: Text(
          'Delete "${widget.test.title}"? This will also remove all grades and submissions linked to it.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancel'),
          ),
          HoldToConfirmButton(
            label: 'Delete',
            onConfirmed: () => Navigator.pop(context, true),
          ),
        ],
      ),
    );
    if (confirm != true) return;

    setState(() => _deleting = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.deleteTest(widget.test.id);
      // Don't setState here — the parent will remove this widget when the
      // provider refreshes. Calling setState during parent rebuild causes
      // a Flutter web crash (blank page).
      if (mounted) {
        ref.invalidate(teacherTestsProvider);
        ref.invalidate(teacherOfflineTestsProvider);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Error: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error),
        );
        setState(() => _deleting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final test = widget.test;
    final isOnline = test.testType == 'online';
    final accentColor = isOnline ? AppColors.secondary : AppColors.accent;
    final isGenerating = test.isGenerating;
    final isFailed = test.generationFailed;
    // A generating/failed placeholder has no questions to open yet.
    final isLocked = isGenerating || isFailed;

    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      decoration: mindForgeCardDecoration(),
      child: Column(
        children: [
          // Transparent Material so the row's tap ink paints inside the card;
          // otherwise the card's coloured DecoratedBox hides it and Flutter
          // asserts in debug.
          Material(
            type: MaterialType.transparency,
            child: ListTile(
            onTap: isLocked
                ? null
                : () => Navigator.push(
                      context,
                      MaterialPageRoute(
                          builder: (_) => TestDetailScreen(test: test)),
                    ),
            leading: CircleAvatar(
              backgroundColor:
                  (isFailed ? AppColors.error : accentColor).withValues(alpha: 0.15),
              child: isGenerating
                  ? SizedBox(
                      width: 18, height: 18,
                      child: CircularProgressIndicator(
                          strokeWidth: 2, color: accentColor),
                    )
                  : Icon(
                      isFailed
                          ? Icons.error_outline
                          : (isOnline ? Icons.computer : Icons.print_outlined),
                      color: isFailed ? AppColors.error : accentColor,
                    ),
            ),
            title: Text(test.title,
                style: const TextStyle(fontWeight: FontWeight.w600)),
            subtitle: Text(
                isGenerating
                    ? 'Generating quiz from your slides…'
                    : isFailed
                        ? (test.generationError ??
                            "Couldn't generate a quiz — tap Delete to dismiss.")
                        : '${test.subject} • Grade ${test.grade} • ${test.questionCount} Qs • ${fmtMarks(test.totalMarks)} marks',
                overflow: TextOverflow.ellipsis,
                maxLines: 3,
            ),
            trailing: isLocked
                ? null
                : const Icon(Icons.chevron_right,
                    size: 16, color: AppColors.textMuted),
            ),
          ),

          // ── Action bar (status + publish + delete) ────────────────────────
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 0, 12, 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // Status label
                if (isGenerating)
                  const Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      SizedBox(
                        width: 11, height: 11,
                        child: CircularProgressIndicator(strokeWidth: 1.6),
                      ),
                      SizedBox(width: 6),
                      Text('Generating quiz…',
                          style: TextStyle(
                              fontSize: 11, color: AppColors.warning)),
                    ],
                  )
                else if (isFailed)
                  const Text('Generation failed',
                      style: TextStyle(fontSize: 11, color: AppColors.error))
                // Drafts have no deadline until published (migration 045), so
                // this can't require one.
                else if (isOnline)
                  Text(
                    (test.isGraded || test.isExpired)
                        ? 'Completed'
                        : !test.isPublished
                            ? 'Draft'
                            : test.expiresAt != null
                                ? 'Active • expires ${_expiryStr(test.expiresAt!)}'
                                : 'Active',
                    style: TextStyle(
                      fontSize: 11,
                      color: (test.isGraded || test.isExpired)
                          ? AppColors.success
                          : test.isPublished
                              ? AppColors.success
                              : AppColors.warning,
                    ),
                  )
                else if (!isOnline)
                  Text(
                    // Marks are in, but the paper itself is still hidden
                    // from students: "Completed" alone hid that.
                    test.isGraded
                        ? (test.isPublished ? 'Completed' : 'Marked • draft')
                        : test.isPublished
                            ? 'Published'
                            : 'Draft',
                    style: TextStyle(
                      fontSize: 11,
                      color: test.isPublished
                          ? AppColors.success
                          : AppColors.warning,
                    ),
                  ),

                const SizedBox(height: 6),

                // Buttons — right-aligned; wrap to a new line on narrow
                // (phone) screens so the Delete button is never pushed off
                // the right edge and clipped.
                Wrap(
                  alignment: WrapAlignment.end,
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    // Publish / Unpublish — only for a teacher who may manage
                    // the test, hidden once completed and while an auto-quiz
                    // is generating/failed.
                    if (test.canManage &&
                        !isLocked &&
                        !(test.isGraded || test.isExpired))
                      if (_publishing)
                        const SizedBox(
                            width: 20, height: 20,
                            child: CircularProgressIndicator(strokeWidth: 2))
                      else
                        OutlinedButton.icon(
                          icon: Icon(
                            test.isPublished
                                ? Icons.visibility_off
                                : Icons.publish,
                            size: 14,
                          ),
                          label: Text(
                            test.isPublished ? 'Unpublish' : 'Publish',
                            style: const TextStyle(fontSize: 12),
                          ),
                          style: OutlinedButton.styleFrom(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 10, vertical: 4),
                            minimumSize: Size.zero,
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                            foregroundColor: test.isPublished
                                ? AppColors.error
                                : AppColors.success,
                            side: BorderSide(
                              color: test.isPublished
                                  ? AppColors.error
                                  : AppColors.success,
                            ),
                          ),
                          onPressed: _togglePublish,
                        ),

                    // Retry — only for a failed auto-quiz the teacher manages
                    if (isFailed && test.canManage) ...[
                      if (_retrying)
                        const SizedBox(
                            width: 20, height: 20,
                            child: CircularProgressIndicator(strokeWidth: 2))
                      else
                        OutlinedButton.icon(
                          icon: const Icon(Icons.refresh, size: 14),
                          label: const Text('Retry',
                              style: TextStyle(fontSize: 12)),
                          style: OutlinedButton.styleFrom(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 10, vertical: 4),
                            minimumSize: Size.zero,
                            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                            foregroundColor: AppColors.primary,
                            side: BorderSide(color: AppColors.primary),
                          ),
                          onPressed: _retryGeneration,
                        ),
                    ],

                    // Delete — not offered on another teacher's test, which
                    // the server refuses (#40)
                    if (!test.canManage)
                      const SizedBox.shrink()
                    else if (_deleting)
                      const SizedBox(
                          width: 20, height: 20,
                          child: CircularProgressIndicator(strokeWidth: 2))
                    else
                      OutlinedButton.icon(
                        icon: const Icon(Icons.delete_outline, size: 14),
                        label: const Text('Delete',
                            style: TextStyle(fontSize: 12)),
                        style: OutlinedButton.styleFrom(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 10, vertical: 4),
                          minimumSize: Size.zero,
                          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                          foregroundColor: AppColors.error,
                          side: const BorderSide(color: AppColors.error),
                        ),
                        onPressed: _deleteTest,
                      ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String _expiryStr(DateTime dt) {
    // Days and hours: a fresh 3-day test read "expires 2d" (whole days only).
    final diff = dt.difference(DateTime.now());
    if (diff.inDays > 0) {
      final h = diff.inHours % 24;
      return h == 0 ? '${diff.inDays}d' : '${diff.inDays}d ${h}h';
    }
    if (diff.inHours > 0) return '${diff.inHours}h';
    return '${diff.inMinutes}m';
  }
}
