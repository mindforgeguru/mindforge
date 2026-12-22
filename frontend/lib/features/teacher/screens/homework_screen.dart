import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:intl/intl.dart';

import '../../../core/utils/school_time.dart';
import '../../../core/providers/school_grades_provider.dart';
import '../../../core/models/homework.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../../../core/api/api_client.dart';
import '../utils/your_class.dart';
import '../providers/teacher_provider.dart';
import '../widgets/teacher_scaffold.dart';
import '../../../core/utils/api_error.dart';
import 'package:mindforge/core/utils/text_limit.dart';
import 'package:mindforge/core/utils/unsaved_guard.dart';
import '../../../core/widgets/hold_to_confirm_button.dart';
import '../../../core/providers/school_subjects_provider.dart';

// ─── Responsive helpers (local) ───────────────────────────────────────────────
// Scale a base value linearly with screen width (reference = 390 px).
double _s(BuildContext ctx, double base,
    {double min = 0, double max = double.infinity}) {
  final w = MediaQuery.of(ctx).size.width;
  final scaled = base * (w / 390.0);
  return scaled.clamp(
      min == 0 ? base * 0.75 : min, max == double.infinity ? base * 1.4 : max);
}

double _fs(BuildContext ctx, double base, {double min = 10, double max = 22}) =>
    _s(ctx, base, min: min, max: max);

// ─── Screen ───────────────────────────────────────────────────────────────────

class TeacherHomeworkScreen extends ConsumerStatefulWidget {
  const TeacherHomeworkScreen({super.key});

  @override
  ConsumerState<TeacherHomeworkScreen> createState() =>
      _TeacherHomeworkScreenState();
}

class _TeacherHomeworkScreenState extends ConsumerState<TeacherHomeworkScreen> {
  @override
  Widget build(BuildContext context) {
    return TeacherScaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(
            'Homework Review',
            style: GoogleFonts.poppins(
              fontSize: _fs(context, 16, min: 14, max: 20),
              fontWeight: FontWeight.w700,
              color: Colors.white,
            ),
          ),
        ),
        backgroundColor: AppColors.primary,
      ),
      body: const _HomeworkTab(),
    );
  }
}

// ─── Homework Tab ─────────────────────────────────────────────────────────────

// Review-status filter for the homework list.
enum _HwFilter { all, pending, done }

class _HomeworkTab extends ConsumerStatefulWidget {
  const _HomeworkTab();

  @override
  ConsumerState<_HomeworkTab> createState() => _HomeworkTabState();
}

class _HomeworkTabState extends ConsumerState<_HomeworkTab> {
  // null until the teacher picks one; until then her own grade (her class
  // today, else the one she teaches most), or the school's first.
  int? _gradeChoice;
  int get _selectedGrade => startingGrade(
      ref.read(schoolGradesProvider),
      _gradeChoice ??
          yourGrade(ref.read(myTimetableProvider).valueOrNull ?? const [],
              schoolNow()));
  _HwFilter _filter = _HwFilter.all;

  @override
  Widget build(BuildContext context) {
    final mq = MediaQuery.of(context);
    final sw = mq.size.width;
    final hPad = _s(context, 14, min: 10, max: 20);
    ref.watch(schoolGradesProvider); // _selectedGrade follows it
    ref.watch(myTimetableProvider); // and her timetable, once loaded
    final hwAsync = ref.watch(teacherHomeworkProvider(_selectedGrade));

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        // ── Grade selector — full-width segmented ─────────────────────────
        Padding(
          padding: EdgeInsets.fromLTRB(hPad, _s(context, 12, min: 8, max: 16),
              hPad, _s(context, 8, min: 6, max: 12)),
          child: _GradeSelector(
            selected: _selectedGrade,
            onChanged: (g) => setState(() => _gradeChoice = g),
          ),
        ),

        // ── Status filter — All / Pending / Done ──────────────────────────
        Padding(
          padding: EdgeInsets.fromLTRB(
              hPad, 0, hPad, _s(context, 8, min: 6, max: 12)),
          child: _SegmentedFilter(
            selected: _filter,
            onChanged: (f) => setState(() => _filter = f),
          ),
        ),

        // ── Action buttons — Assign + No homework ─────────────────────────
        Padding(
          padding: EdgeInsets.fromLTRB(
              hPad, 0, hPad, _s(context, 8, min: 6, max: 12)),
          child: Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: () => _showCreateDialog(context),
                  icon:
                      Icon(Icons.add, size: _s(context, 16, min: 14, max: 20)),
                  label: Text(
                    'Assign Homework',
                    style: GoogleFonts.poppins(
                      fontSize: _fs(context, 13, min: 11, max: 15),
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.accent,
                    minimumSize: const Size(double.infinity, 46),
                  ),
                ),
              ),
              SizedBox(width: _s(context, 8, min: 6, max: 12)),
              OutlinedButton.icon(
                onPressed: () => _markNoHomework(context),
                icon: Icon(Icons.event_busy_outlined,
                    size: _s(context, 16, min: 14, max: 20)),
                label: Text(
                  'No homework',
                  style: GoogleFonts.poppins(
                    fontSize: _fs(context, 12, min: 10, max: 14),
                    fontWeight: FontWeight.w600,
                  ),
                ),
                style: OutlinedButton.styleFrom(
                  foregroundColor: AppColors.primary,
                  side: BorderSide(
                      color: AppColors.primary.withValues(alpha: 0.4)),
                  minimumSize: const Size(0, 46),
                  padding: EdgeInsets.symmetric(
                      horizontal: _s(context, 12, min: 8, max: 16)),
                ),
              ),
            ],
          ),
        ),

        // ── Homework list ─────────────────────────────────────────────────
        Expanded(
          child: hwAsync.when(
            loading: () => const ShimmerList(),
            error: (e, _) => ErrorView(
              error: e,
              onRetry: () =>
                  ref.invalidate(teacherHomeworkProvider(_selectedGrade)),
            ),
            data: (list) {
              final filtered = switch (_filter) {
                _HwFilter.all => list,
                _HwFilter.pending =>
                  list.where((h) => !h.reviewComplete).toList(),
                _HwFilter.done => list.where((h) => h.reviewComplete).toList(),
              };
              if (filtered.isEmpty) {
                return _EmptyState(
                  icon: Icons.assignment_outlined,
                  message: switch (_filter) {
                    _HwFilter.all => 'No homework assigned yet',
                    _HwFilter.pending => 'Nothing pending review',
                    _HwFilter.done => 'Nothing reviewed yet',
                  },
                );
              }
              return RefreshIndicator(
                onRefresh: () async =>
                    ref.invalidate(teacherHomeworkProvider(_selectedGrade)),
                child: ListView.separated(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(
                    hPad,
                    _s(context, 4, min: 2, max: 8),
                    hPad,
                    _s(context, 24, min: 16, max: 32),
                  ),
                  itemCount: filtered.length,
                  separatorBuilder: (_, __) =>
                      SizedBox(height: _s(context, 8, min: 6, max: 12)),
                  itemBuilder: (ctx, i) => _HomeworkCard(
                    hw: filtered[i],
                    screenWidth: sw,
                    onDelete: () => _confirmDelete(filtered[i]),
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }

  // Delete is permanent and removes the homework for every teacher and
  // student, so it asks first — it used to go on a single tap (#2).
  Future<void> _confirmDelete(HomeworkModel hw) async {
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete homework?'),
        content: Text(
            '"${hw.title}" will be permanently deleted for every teacher and '
            'student in Grade ${hw.grade}. This cannot be undone.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel')),
          HoldToConfirmButton(
            label: 'Delete',
            onConfirmed: () => Navigator.pop(ctx, true),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      await ref.read(apiClientProvider).deleteHomework(hw.id);
      ref.invalidate(teacherHomeworkProvider(_selectedGrade));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
              content: Text('Delete failed: ${apiErrorMessage(e)}'),
              backgroundColor: AppColors.error),
        );
      }
    }
  }

  void _showCreateDialog(BuildContext context) {
    showDialog(
      context: context,
      useRootNavigator: false,
      builder: (_) => _CreateHomeworkDialog(
        selectedGrade: _selectedGrade,
        onCreated: () =>
            ref.invalidate(teacherHomeworkProvider(_selectedGrade)),
      ),
    );
  }

  Future<void> _markNoHomework(BuildContext context) async {
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (ctx) => AlertDialog(
        title: Text(
          'No homework today?',
          style: GoogleFonts.poppins(
              fontWeight: FontWeight.w700,
              fontSize: _fs(context, 16, min: 14, max: 18),
              color: AppColors.primary),
        ),
        content: Text(
          'Mark Grade $_selectedGrade as having no homework today. This '
          'completes the daily homework step — students and parents won\'t '
          'see an assignment.',
          style: GoogleFonts.poppins(fontSize: 13, height: 1.35),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            style: FilledButton.styleFrom(backgroundColor: AppColors.primary),
            child: const Text('Confirm'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    try {
      final api = ref.read(apiClientProvider);
      await api.markNoHomework(_selectedGrade);
      ref.invalidate(teacherHomeworkProvider(_selectedGrade));
      ref.invalidate(teacherTodayWorkflowProvider);
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Marked no homework for Grade $_selectedGrade today.'),
          backgroundColor: AppColors.success,
        ),
      );
    } on DioException catch (e) {
      if (!context.mounted) return;
      final detail =
          e.response?.data is Map ? (e.response!.data as Map)['detail'] : null;
      final code = detail is Map ? detail['code'] : null;
      if (e.response?.statusCode == 409 && code == 'homework_review_pending') {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            backgroundColor: AppColors.warning,
            content: Text(
              "Mark the last homework's completion before marking no homework.",
            ),
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Failed: ${apiErrorMessage(e)}')),
        );
      }
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Failed: ${apiErrorMessage(e)}')),
      );
    }
  }
}

// ─── Create Homework Dialog ───────────────────────────────────────────────────

class _CreateHomeworkDialog extends ConsumerStatefulWidget {
  final int selectedGrade;
  final VoidCallback onCreated;

  const _CreateHomeworkDialog({
    required this.selectedGrade,
    required this.onCreated,
  });

  @override
  ConsumerState<_CreateHomeworkDialog> createState() =>
      _CreateHomeworkDialogState();
}

class _CreateHomeworkDialogState extends ConsumerState<_CreateHomeworkDialog>
    with UnsavedChangesGuard {
  @override
  bool get hasUnsavedChanges =>
      _title.trim().isNotEmpty || _description.trim().isNotEmpty;

  @override
  String get unsavedMessage => "This homework hasn't been assigned yet.";

  final _formKey = GlobalKey<FormState>();
  // Set by a submit that fails: from then on each field re-checks as it is
  // edited, so its error clears once fixed instead of staying until Send.
  bool _showErrors = false;
  late int _grade;
  // No default: it used to start on the first subject in the app
  // (Mathematics), so a Physics teacher who didn't open the list posted
  // Mathematics homework. The Tests and Knowledge Base forms already make
  // the teacher choose.
  String? _subject;
  String _title = '';
  String _description = '';
  String _type = 'written';
  DateTime? _dueDate;
  bool _loading = false;
  // Shown inside the dialog: a SnackBar would land on the page behind the
  // dialog's scrim, where it can barely be read (#7).
  String? _error;
  bool _errorIsWarning = false;

  @override
  void initState() {
    super.initState();
    _grade = widget.selectedGrade;
  }

  @override
  Widget build(BuildContext context) {
    final sw = MediaQuery.of(context).size.width;
    // Dialog width: at most 90% of screen, capped at 480
    final dialogWidth = (sw * 0.9).clamp(280.0, 480.0);

    return guardUnsavedPopup(saving: _loading, child: AlertDialog(
      title: FittedBox(
        fit: BoxFit.scaleDown,
        alignment: Alignment.centerLeft,
        child: Text(
          'Assign Homework',
          style: GoogleFonts.poppins(
            fontWeight: FontWeight.w700,
            fontSize: _fs(context, 16, min: 14, max: 18),
            color: AppColors.primary,
          ),
        ),
      ),
      contentPadding: EdgeInsets.fromLTRB(_s(context, 20, min: 14, max: 24), 12,
          _s(context, 20, min: 14, max: 24), 0),
      content: SizedBox(
        width: dialogWidth,
        child: Form(
          key: _formKey,
          autovalidateMode: _showErrors
              ? AutovalidateMode.onUserInteraction
              : AutovalidateMode.disabled,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // Grade
                DropdownButtonFormField<int>(
                  initialValue: _grade,
                  decoration: const InputDecoration(labelText: 'Grade'),
                  items: pickableGrades(ref.watch(schoolGradesProvider), keep: _grade)
                      .map((g) => DropdownMenuItem(
                            value: g,
                            child: Text('Grade $g'),
                          ))
                      .toList(),
                  onChanged: (v) => setState(() {
                    _grade = v!;
                    _subject = subjectForGrade(
                        ref.read(schoolSubjectsProvider), _subject, v);
                  }),
                ),
                SizedBox(height: _s(context, 10, min: 8, max: 14)),
                // Subject
                DropdownButtonFormField<String>(
                  initialValue: _subject,
                  decoration: const InputDecoration(labelText: 'Subject'),
                  hint: const Text('Select Subject'),
                  isExpanded: true,
                  items: pickableSubjects(
                          subjectNames(ref.watch(schoolSubjectsProvider), grade: _grade),
                          keep: _subject)
                      .map((s) => DropdownMenuItem(
                            value: s,
                            child: Text(s, overflow: TextOverflow.ellipsis),
                          ))
                      .toList(),
                  onChanged: (v) => setState(() => _subject = v),
                  validator: (v) => v == null ? 'Choose a subject' : null,
                ),
                SizedBox(height: _s(context, 10, min: 8, max: 14)),
                // Title
                TextFormField(
                  decoration: const InputDecoration(labelText: 'Title'),
                  maxLength: 300,
                  inputFormatters: const [CodePointLimit(300)],
                  buildCounter: codePointCounter(() => _title, 300),
                  onChanged: (v) => _title = v,
                  validator: (v) =>
                      v == null || v.trim().isEmpty ? 'Required' : null,
                ),
                SizedBox(height: _s(context, 10, min: 8, max: 14)),
                // Type — use Wrap so chips never overflow dialog
                Wrap(
                  spacing: _s(context, 8, min: 6, max: 12),
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      'Type:',
                      style: GoogleFonts.poppins(
                        fontSize: _fs(context, 13, min: 11, max: 15),
                        color: AppColors.textSecondary,
                      ),
                    ),
                    ChoiceChip(
                      label: Text('Written',
                          style: GoogleFonts.poppins(
                              fontSize: _fs(context, 12, min: 10, max: 14))),
                      selected: _type == 'written',
                      onSelected: (_) => setState(() => _type = 'written'),
                      materialTapTargetSize: MaterialTapTargetSize.padded,
                    ),
                    ChoiceChip(
                      label: Text('Online Test',
                          style: GoogleFonts.poppins(
                              fontSize: _fs(context, 12, min: 10, max: 14))),
                      selected: _type == 'online_test',
                      onSelected: (_) => setState(() => _type = 'online_test'),
                      materialTapTargetSize: MaterialTapTargetSize.padded,
                    ),
                  ],
                ),
                SizedBox(height: _s(context, 10, min: 8, max: 14)),
                // Description / link
                TextFormField(
                  decoration: InputDecoration(
                    labelText: _type == 'online_test'
                        ? 'Test Link / Instructions'
                        : 'Description / Instructions',
                  ),
                  maxLines: 3,
                  maxLength: 2000,
                  inputFormatters: const [CodePointLimit(2000)],
                  buildCounter: codePointCounter(() => _description, 2000),
                  onChanged: (v) => _description = v,
                ),
                SizedBox(height: _s(context, 10, min: 8, max: 14)),
                // Due date
                Material(
                  color: Colors.transparent,
                  child: InkWell(
                    onTap: () async {
                      final picked = await showDatePicker(
                        context: context,
                        initialDate:
                            schoolNow().add(const Duration(days: 1)),
                        firstDate: schoolNow(),
                        lastDate: schoolNow().add(const Duration(days: 365)),
                      );
                      if (picked != null) {
                        setState(() => _dueDate = picked);
                      }
                    },
                    borderRadius: BorderRadius.circular(8),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      child: Row(
                        children: [
                          Icon(Icons.calendar_today_outlined,
                              size: _s(context, 18, min: 16, max: 22),
                              color: AppColors.accent),
                          SizedBox(width: _s(context, 8, min: 6, max: 12)),
                          Expanded(
                            child: Text(
                              _dueDate == null
                                  ? 'Set Due Date (optional)'
                                  : 'Due: ${DateFormat('dd MMM yyyy').format(_dueDate!)}',
                              style: GoogleFonts.poppins(
                                fontSize: _fs(context, 13, min: 11, max: 15),
                                color: _dueDate == null
                                    ? AppColors.textSecondary
                                    : AppColors.primary,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
                SizedBox(height: _s(context, 4, min: 2, max: 8)),
                if (_error != null)
                  Container(
                    margin: const EdgeInsets.only(top: 6),
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: (_errorIsWarning
                              ? AppColors.warning
                              : AppColors.error)
                          .withValues(alpha: 0.10),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      _error!,
                      style: GoogleFonts.poppins(
                        fontSize: _fs(context, 12, min: 11, max: 14),
                        color: AppColors.textPrimary,
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: Text('Cancel',
              style: GoogleFonts.poppins(
                  fontSize: _fs(context, 13, min: 11, max: 15))),
        ),
        FilledButton(
          onPressed: _loading ? null : _submit,
          style: FilledButton.styleFrom(
              backgroundColor: AppColors.primary,
              minimumSize: const Size(80, 44)),
          child: _loading
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(
                      strokeWidth: 2, color: Colors.white))
              : Text('Assign',
                  style: GoogleFonts.poppins(
                      fontSize: _fs(context, 13, min: 11, max: 15),
                      fontWeight: FontWeight.w600)),
        ),
      ],
    ));
  }

  Future<void> _submit() async {
    if (_loading) return;
    if (!_formKey.currentState!.validate()) {
      setState(() => _showErrors = true);
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final api = ref.read(apiClientProvider);
      await api.createHomework({
        'grade': _grade,
        'subject': _subject!,
        'title': _title,
        'description': _description.isNotEmpty ? _description : null,
        'homework_type': _type,
        'due_date': _dueDate?.toIso8601String().substring(0, 10),
      });
      ref.invalidate(teacherTodayWorkflowProvider);
      // The dashboard's "Recent Homework" card reads from the summary, so it
      // needs invalidating too. RealtimeSync does this when the WS event
      // lands, but the teacher who just assigned it shouldn't have to wait on
      // a round trip through the socket to see their own change.
      ref.invalidate(teacherDashboardSummaryProvider);
      widget.onCreated();
      if (mounted) Navigator.pop(context);
    } on DioException catch (e) {
      // 409 = workflow gate: there is HW for this grade due today/earlier
      // whose review hasn't been finished. Surface a clear message instead
      // of dumping the raw error.
      if (mounted) {
        final detail = e.response?.data is Map
            ? (e.response!.data as Map)['detail']
            : null;
        final code = detail is Map ? detail['code'] : null;
        final pending = e.response?.statusCode == 409 &&
            code == 'homework_review_pending';
        setState(() {
          _errorIsWarning = pending;
          _error = pending
              ? "Mark the last homework's completion before assigning new homework."
              : 'Failed: ${apiErrorMessage(e)}';
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorIsWarning = false;
          _error = 'Failed: ${apiErrorMessage(e)}';
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }
}

// ─── Homework Card ─────────────────────────────────────────────────────────────

class _HomeworkCard extends StatelessWidget {
  final HomeworkModel hw;
  final double screenWidth;
  final VoidCallback onDelete;

  const _HomeworkCard({
    required this.hw,
    required this.screenWidth,
    required this.onDelete,
  });

  @override
  Widget build(BuildContext context) {
    final isOnline = hw.isOnlineTest;
    final pad = _s(context, 14, min: 10, max: 20);

    // Review status shown as a pill in the top-right corner:
    // orange = review pending, green = review complete.
    final done = hw.reviewComplete;

    return LayoutBuilder(builder: (context, constraints) {
      return Material(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        clipBehavior: Clip.antiAlias,
        elevation: 0,
        child: InkWell(
          onTap: () => context.go(
            '${RouteNames.teacherDashboard}/homework/${hw.id}/completions',
          ),
          child: Ink(
            width: constraints.maxWidth,
            padding: EdgeInsets.all(pad),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.divider, width: 1),
              boxShadow: const [
                BoxShadow(
                    color: Color(0x0C1D3557),
                    blurRadius: 10,
                    offset: Offset(0, 3)),
              ],
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // ── Badge row — type, subject, status all same shape ──────
                Row(
                  children: [
                    // Type badge
                    _Badge(
                      label: isOnline ? 'Online Test' : 'Written',
                      color: isOnline ? AppColors.accent : AppColors.primary,
                    ),
                    SizedBox(width: _s(context, 6, min: 4, max: 10)),
                    // Subject — flexible, won't overflow
                    Flexible(
                      child: _Badge(
                        label: hw.subject,
                        color: AppColors.textSecondary,
                        bg: AppColors.iconContainer,
                        maxLines: 1,
                      ),
                    ),
                    SizedBox(width: _s(context, 6, min: 4, max: 10)),
                    // Status badge — same shape/size, sits next to the subject
                    _Badge(
                      label: done ? 'Done' : 'Pending',
                      color: Colors.white,
                      bg: done
                          ? const Color(0xFF2E7D52)
                          : const Color(0xFFE8821E),
                    ),
                  ],
                ),

                SizedBox(height: _s(context, 8, min: 6, max: 12)),

                // ── Title ─────────────────────────────────────────────────
                Text(
                  hw.title,
                  style: GoogleFonts.poppins(
                    fontSize: _fs(context, 14, min: 12, max: 17),
                    fontWeight: FontWeight.w700,
                    color: AppColors.primary,
                  ),
                ),

                // ── Description ───────────────────────────────────────────
                if (hw.description != null && hw.description!.isNotEmpty) ...[
                  SizedBox(height: _s(context, 4, min: 3, max: 8)),
                  Text(
                    hw.description!,
                    style: GoogleFonts.poppins(
                      fontSize: _fs(context, 12, min: 11, max: 14),
                      color: AppColors.textSecondary,
                      height: 1.4,
                    ),
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],

                SizedBox(height: _s(context, 8, min: 6, max: 12)),

                // ── Footer row + delete ───────────────────────────────────
                Row(
                  children: [
                    Expanded(
                      child: Wrap(
                        spacing: _s(context, 12, min: 8, max: 16),
                        runSpacing: 4,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          _MetaChip(
                            icon: Icons.school_outlined,
                            label: 'Grade ${hw.grade}',
                          ),
                          if (hw.dueDate != null)
                            _MetaChip(
                              icon: Icons.calendar_today_outlined,
                              label:
                                  'Due ${DateFormat('dd MMM').format(hw.dueDate!)}',
                            ),
                          _MetaChip(
                            icon: Icons.access_time_outlined,
                            label: DateFormat('dd MMM').format(hw.createdAt),
                          ),
                        ],
                      ),
                    ),
                    // Delete — compact tap target aligned with the footer
                    Semantics(
                      button: true,
                      label: 'Delete homework',
                      child: InkWell(
                        onTap: onDelete,
                        borderRadius: BorderRadius.circular(8),
                        child: Padding(
                          padding: const EdgeInsets.all(6),
                          child: Icon(
                            Icons.delete_outline,
                            color: AppColors.error,
                            size: _s(context, 20, min: 18, max: 24),
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      );
    });
  }
}

// Full-width grade selector — equal-width pills, selected one filled navy.
class _GradeSelector extends ConsumerWidget {
  final int selected;
  final ValueChanged<int> onChanged;
  const _GradeSelector({required this.selected, required this.onChanged});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final grades =
        pickableGrades(ref.watch(schoolGradesProvider), keep: selected);
    return Row(
      children: [
        for (int i = 0; i < grades.length; i++) ...[
          if (i > 0) SizedBox(width: _s(context, 8, min: 6, max: 12)),
          Expanded(child: _seg(context, grades[i])),
        ],
      ],
    );
  }

  Widget _seg(BuildContext context, int g) {
    final isSel = selected == g;
    return GestureDetector(
      onTap: () => onChanged(g),
      behavior: HitTestBehavior.opaque,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        padding:
            EdgeInsets.symmetric(vertical: _s(context, 9, min: 7, max: 12)),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: isSel ? AppColors.primary : Colors.white,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(
            color: isSel ? AppColors.primary : AppColors.divider,
            width: 1,
          ),
        ),
        child: Text(
          'Grade $g',
          style: GoogleFonts.poppins(
            fontSize: _fs(context, 13, min: 11, max: 15),
            fontWeight: FontWeight.w600,
            color: isSel ? Colors.white : AppColors.primary,
          ),
        ),
      ),
    );
  }
}

// Segmented All / Pending / Done filter (matches the iOS-style control).
class _SegmentedFilter extends StatelessWidget {
  final _HwFilter selected;
  final ValueChanged<_HwFilter> onChanged;
  const _SegmentedFilter({required this.selected, required this.onChanged});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(3),
      decoration: BoxDecoration(
        color: AppColors.iconContainer,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        children: [
          _seg(context, 'All', _HwFilter.all),
          _seg(context, 'Pending', _HwFilter.pending),
          _seg(context, 'Done', _HwFilter.done),
        ],
      ),
    );
  }

  Widget _seg(BuildContext context, String label, _HwFilter value) {
    final isSel = selected == value;
    return Expanded(
      child: GestureDetector(
        onTap: () => onChanged(value),
        behavior: HitTestBehavior.opaque,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 150),
          padding:
              EdgeInsets.symmetric(vertical: _s(context, 8, min: 6, max: 11)),
          alignment: Alignment.center,
          decoration: BoxDecoration(
            color: isSel ? Colors.white : Colors.transparent,
            borderRadius: BorderRadius.circular(8),
            boxShadow: isSel
                ? const [
                    BoxShadow(
                        color: Color(0x14000000),
                        blurRadius: 4,
                        offset: Offset(0, 1)),
                  ]
                : null,
          ),
          child: Text(
            label,
            style: GoogleFonts.poppins(
              fontSize: _fs(context, 12, min: 10, max: 14),
              fontWeight: FontWeight.w600,
              color: isSel ? AppColors.primary : AppColors.textSecondary,
            ),
          ),
        ),
      ),
    );
  }
}

// ─── Shared micro-widgets ─────────────────────────────────────────────────────

class _Badge extends StatelessWidget {
  final String label;
  final Color color;
  final Color? bg;
  final int maxLines;

  const _Badge({
    required this.label,
    required this.color,
    this.bg,
    this.maxLines = 1,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: EdgeInsets.symmetric(
        horizontal: _s(context, 8, min: 6, max: 12),
        vertical: _s(context, 3, min: 2, max: 5),
      ),
      decoration: BoxDecoration(
        color: bg ?? color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        label,
        style: GoogleFonts.poppins(
          fontSize: _fs(context, 10, min: 9, max: 12),
          fontWeight: FontWeight.w600,
          color: color,
        ),
        maxLines: maxLines,
        overflow: TextOverflow.ellipsis,
      ),
    );
  }
}

class _MetaChip extends StatelessWidget {
  final IconData icon;
  final String label;

  const _MetaChip({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon,
            size: _s(context, 13, min: 11, max: 15),
            color: AppColors.textMuted),
        SizedBox(width: _s(context, 4, min: 3, max: 6)),
        Text(
          label,
          style: GoogleFonts.poppins(
            fontSize: _fs(context, 11, min: 10, max: 13),
            color: AppColors.textMuted,
          ),
        ),
      ],
    );
  }
}

// ─── Empty State ──────────────────────────────────────────────────────────────

class _EmptyState extends StatelessWidget {
  final IconData icon;
  final String message;

  const _EmptyState({required this.icon, required this.message});

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, constraints) {
      final iconSize = (constraints.maxWidth * 0.16).clamp(40.0, 64.0);
      return Center(
        child: Padding(
          padding: EdgeInsets.symmetric(
              horizontal: _s(context, 32, min: 24, max: 48)),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon,
                  size: iconSize,
                  color: AppColors.textMuted.withValues(alpha: 0.4)),
              SizedBox(height: _s(context, 14, min: 10, max: 20)),
              Text(
                message,
                style: GoogleFonts.poppins(
                  fontSize: _fs(context, 14, min: 12, max: 16),
                  color: AppColors.textMuted,
                ),
                textAlign: TextAlign.center,
              ),
            ],
          ),
        ),
      );
    });
  }
}
