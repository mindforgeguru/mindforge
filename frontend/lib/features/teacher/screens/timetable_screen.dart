import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../../../core/utils/school_time.dart';
import '../../../core/providers/school_grades_provider.dart';
import '../../../core/api/api_client.dart';
import '../../../core/models/timetable.dart';
import '../../../core/models/user.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/holiday_banner.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../../../core/utils/responsive.dart';
import '../utils/your_class.dart';
import '../providers/teacher_provider.dart';
import '../widgets/teacher_scaffold.dart';
import '../../../core/widgets/school_logo.dart';
import '../../../core/utils/api_error.dart';
import '../../../core/utils/a11y.dart';
import '../../../core/utils/unassigned_classes.dart';
import '../../../core/utils/unsaved_guard.dart';
import 'package:mindforge/core/utils/text_limit.dart';
import '../../../core/widgets/hold_to_confirm_button.dart';
import '../../../core/providers/school_subjects_provider.dart';

class TeacherTimetableScreen extends ConsumerStatefulWidget {
  const TeacherTimetableScreen({super.key});

  @override
  ConsumerState<TeacherTimetableScreen> createState() =>
      _TeacherTimetableScreenState();
}

class _TeacherTimetableScreenState
    extends ConsumerState<TeacherTimetableScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabController;

  // When teacher taps "Edit" on the View tab, store grade+date here
  // and force-recreate the Create tab via a ValueKey.
  int? _createGrade; // null: the school's first grade
  DateTime? _createDate;
  // Key changes each time an edit is requested → _CreateTab rebuilds fresh
  int _createKey = 0;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _editTimetable(int grade, DateTime date) async {
    // Opening another day replaces the editor, with anything unsaved in it.
    if (!await mayLeave() || !mounted) return;
    setState(() {
      _createGrade = grade;
      _createDate = date;
      _createKey++;
    });
    _tabController.animateTo(1);
  }

  @override
  Widget build(BuildContext context) {
    // Render the same mobile-styled layout everywhere — TeacherScaffold caps
    // it at a 600 px centred column on web (matching the dashboard + parent
    // app). The inner wide-mode Row branches throughout this file are
    // suppressed below by forcing each local `isWide` to `false`.
    return TeacherScaffold(
      appBar: AppBar(
        title: const Text('Timetable'),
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
            Tab(icon: Icon(Icons.calendar_today_outlined), text: 'My Timetable'),
            Tab(icon: Icon(Icons.edit_calendar_outlined), text: 'Create / Edit'),
            Tab(icon: Icon(Icons.grid_view_outlined), text: 'Full Timetable'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabController,
        children: [
          _ViewTab(onEditTimetable: _editTimetable),
          _CreateTab(
            key: ValueKey(_createKey),
            // Read once when the tab opens, so a timetable loading late
            // can't switch the grade under her edits.
            initialGrade: startingGrade(
                ref.watch(schoolGradesProvider),
                _createGrade ??
                    yourGrade(
                        ref.watch(myTimetableProvider).valueOrNull ?? const [],
                        schoolNow())),
            initialDate: _createDate,
          ),
          _FullTimetableTab(onEditTimetable: _editTimetable),
        ],
      ),
    );
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// VIEW TAB
// ══════════════════════════════════════════════════════════════════════════════

class _ViewTab extends ConsumerStatefulWidget {
  final void Function(int grade, DateTime date) onEditTimetable;
  const _ViewTab({required this.onEditTimetable});

  @override
  ConsumerState<_ViewTab> createState() => _ViewTabState();
}

class _ViewTabState extends ConsumerState<_ViewTab> {
  late DateTime _selectedDate;
  late DateTime _weekStart;

  @override
  void initState() {
    super.initState();
    final now = schoolNow();
    // Saturday is a working day at our school; only Sunday (weekday 7) jumps
    // forward to Monday.
    _selectedDate = now.weekday == DateTime.sunday
        ? now.add(const Duration(days: 1))
        : now;
    _weekStart = _selectedDate.subtract(Duration(days: _selectedDate.weekday - 1));
  }

  @override
  Widget build(BuildContext context) {
    final myTimetableAsync = ref.watch(myTimetableProvider);
    final configAsync = ref.watch(teacherTimetableConfigProvider);
    final today = schoolNow();

    return myTimetableAsync.when(
      loading: () => const ShimmerCards(count: 5, cardHeight: 72),
      error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(myTimetableProvider)),
      data: (slots) {
        // Period times from config
        final periodTimes = <int, (String, String)>{};
        final config = configAsync.valueOrNull;
        if (config?.periodTimes != null) {
          for (final pt in config!.periodTimes!) {
            final m = pt as Map<String, dynamic>;
            periodTimes[m['period'] as int] =
                (m['start'] as String, m['end'] as String);
          }
        }

        // Group by slotDate (String "YYYY-MM-DD")
        final byDate = <String, List<TimetableSlotModel>>{};
        for (final slot in slots) {
          byDate.putIfAbsent(slot.slotDate, () => []).add(slot);
        }

        // Dates that have timetable (used to highlight calendar cells)
        final datesWithTimetable = byDate.keys.toSet();

        // Slots for selected date
        final selectedDateStr = DateFormat('yyyy-MM-dd').format(_selectedDate);
        final selectedSlots =
            List<TimetableSlotModel>.from(byDate[selectedDateStr] ?? [])
              ..sort((a, b) => a.periodNumber.compareTo(b.periodNumber));

        final isToday = _selectedDate.year == today.year &&
            _selectedDate.month == today.month &&
            _selectedDate.day == today.day;
        // Sunday is a day off unless the admin turned on Sunday classes; the
        // server refuses new Sunday periods then.
        final dayOff = _selectedDate.weekday == DateTime.sunday &&
            !(config?.enableWeekends ?? false);


        // ── Day header (mobile only) ───────────────────────────────────────
        final dayHeader = Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          child: Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            decoration: BoxDecoration(
              color: isToday ? AppColors.primary : AppColors.primary.withValues(alpha: 0.08),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    '${DateFormat('EEE').format(_selectedDate)}  ·  ${DateFormat('d MMM yyyy').format(_selectedDate)}',
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      fontSize: 12,
                      color: isToday ? Colors.white : AppColors.primary,
                    ),
                  ),
                ),
                if (isToday)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                    decoration: BoxDecoration(color: AppColors.accent, borderRadius: BorderRadius.circular(20)),
                    child: const Text('TODAY', style: TextStyle(fontSize: 9, color: Colors.white, fontWeight: FontWeight.bold, letterSpacing: 1)),
                  ),
              ],
            ),
          ),
        );

        // ── Period list for selected day ──────────────────────────────────
        final periodList = selectedSlots.isEmpty
                  ? ListView(
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.only(top: 60),
                      children: [Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.event_busy_outlined,
                              size: 40,
                              color: AppColors.textMuted
                                  .withValues(alpha: 0.4)),
                          const SizedBox(height: 8),
                          Text(dayOff ? 'Sunday is a day off' : 'No classes on this day',
                              style: const TextStyle(
                                  color: AppColors.textMuted,
                                  fontSize: 13)),
                          const SizedBox(height: 16),
                          if (dayOff)
                            const Padding(
                              padding: EdgeInsets.symmetric(horizontal: 32),
                              child: Text(
                                'Your school has Sunday classes turned off. '
                                'The admin can turn them on in Timetable Configuration.',
                                textAlign: TextAlign.center,
                                style: TextStyle(
                                    color: AppColors.textMuted, fontSize: 12),
                              ),
                            )
                          else
                          OutlinedButton.icon(
                            icon: const Icon(Icons.edit_calendar_outlined,
                                size: 16),
                            label: const Text('Create Timetable'),
                            onPressed: () => widget.onEditTimetable(
                                8, _selectedDate),
                          ),
                        ],
                      ),
                    )])
                  : ListView.builder(
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
                      itemCount: selectedSlots.length,
                      itemBuilder: (ctx, i) {
                        final slot = selectedSlots[i];
                        final times = periodTimes[slot.periodNumber];
                        return Container(
                          margin: const EdgeInsets.only(bottom: 6),
                          decoration: mindForgeCardDecoration(),
                          child: ListTile(
                            dense: true,
                            contentPadding: const EdgeInsets.symmetric(
                                horizontal: 12, vertical: 0),
                            leading: CircleAvatar(
                              radius: 16,
                              backgroundColor: AppColors.secondary
                                  .withValues(alpha: 0.15),
                              child: Text('P${slot.periodNumber}',
                                  style:       TextStyle(
                                      fontSize: 10,
                                      fontWeight: FontWeight.bold,
                                      color: AppColors.secondaryText)),
                            ),
                            title: Text(
                                slot.subject?.isNotEmpty == true
                                    ? slot.subject!
                                    : slot.teacherUsername ?? 'Period ${slot.periodNumber}',
                                style: const TextStyle(
                                    fontWeight: FontWeight.w600,
                                    fontSize: 13)),
                            subtitle: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Grade ${slot.grade}'
                                  '${times != null ? '  ·  ${times.$1} – ${times.$2}' : ''}',
                                  style: const TextStyle(fontSize: 11),
                                ),
                                if (slot.comment != null && slot.comment!.isNotEmpty)
                                  Padding(
                                    padding: const EdgeInsets.only(top: 3),
                                    child: Row(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        const Icon(Icons.comment_outlined,
                                            size: 11, color: AppColors.textMuted),
                                        const SizedBox(width: 3),
                                        Expanded(
                                          // The whole comment: one line cut
                                          // a 300-character note off with no
                                          // way to read the rest (2026-12-10).
                                          child: Text(slot.comment!,
                                              style: const TextStyle(
                                                  fontSize: 11,
                                                  color: AppColors.textMuted,
                                                  fontStyle: FontStyle.italic)),
                                        ),
                                      ],
                                    ),
                                  ),
                              ],
                            ),
                            trailing:       Icon(Icons.book_outlined,
                                color: AppColors.secondary, size: 18),
                          ),
                        );
                      },
                    );

        // ── Assemble layout ───────────────────────────────────────────────
        return Column(
          children: [
            _WeekStrip(
              weekStart: _weekStart,
              selectedDate: _selectedDate,
              datesWithTimetable: datesWithTimetable,
              onDateSelected: (date) => setState(() => _selectedDate = date),
              onWeekChanged: (newWeekStart) => setState(() => _weekStart = newWeekStart),
            ),
            const Divider(height: 1),
            const SizedBox(height: 4),
            dayHeader,
            const SizedBox(height: 4),
            Expanded(
              child: RefreshIndicator(
                onRefresh: () async {
                  ref.invalidate(myTimetableProvider);
                  ref.invalidate(teacherTimetableConfigProvider);
                },
                child: periodList,
              ),
            ),
          ],
        );
      },
    );
  }

}

// ══════════════════════════════════════════════════════════════════════════════
// CREATE / EDIT TAB
// ══════════════════════════════════════════════════════════════════════════════

class _CreateTab extends ConsumerStatefulWidget {
  final int initialGrade;
  final DateTime? initialDate;

  const _CreateTab({
    super.key,
    this.initialGrade = 8,
    this.initialDate,
  });

  @override
  ConsumerState<_CreateTab> createState() => _CreateTabState();
}

class _CreateTabState extends ConsumerState<_CreateTab>
    with AutomaticKeepAliveClientMixin, UnsavedChangesGuard {
  late int _selectedGrade;

  // Calendar state
  late DateTime _selectedDate;
  late DateTime _weekStart; // Monday of the displayed week

  String get _dateString =>
      DateFormat('yyyy-MM-dd').format(_selectedDate);

  final Map<int, int?> _teacherIds = {};
  final Map<int, String?> _subjects = {};
  final Map<int, String?> _comments = {};
  // Each period as the server had it when the editor was filled — the
  // baseline for "did I change this?" and for the stale-save check.
  final Map<int, TimetableSlotModel> _loaded = {};
  // What _populateFromSlots put in the editor for each period.
  final Map<int, (int?, String?, String?)> _loadedEditor = {};

  int? _populatedGrade;
  String? _populatedDate;
  bool _saving = false;
  // Bumped when a grade change is called off, to redraw the picker.
  int _gradeEpoch = 0;

  static String? _orNull(String? s) => s == null || s.isEmpty ? null : s;

  /// What the editor shows for period [p].
  (int?, String?, String?) _edited(int p) =>
      (_teacherIds[p], _orNull(_subjects[p]), _orNull(_comments[p]));

  bool _periodChanged(int p) {
    final (teacher, subject, comment) = _loadedEditor[p] ?? (null, null, null);
    return _edited(p) != (teacher, _orNull(subject), _orNull(comment));
  }

  @override
  bool get hasUnsavedChanges =>
      {..._teacherIds.keys, ..._subjects.keys, ..._comments.keys}
          .any(_periodChanged);

  @override
  String get unsavedMessage =>
      "The periods you changed haven't been saved yet.";

  // Looking at another tab keeps what's been typed here.
  @override
  bool get wantKeepAlive => hasUnsavedChanges;

  void _edit(VoidCallback change) {
    setState(change);
    updateKeepAlive();
  }

  /// Another grade or day reloads the editor. It dropped unsaved periods
  /// without a word, and during a save sent the rest to the new day.
  Future<void> _switchTo(VoidCallback apply) async {
    if (_saving || (hasUnsavedChanges && !await confirmDiscard())) {
      if (mounted) setState(() => _gradeEpoch++);
      return;
    }
    if (!mounted) return;
    _edit(() {
      apply();
      _resetEditor();
    });
  }

  void _resetEditor() {
    _teacherIds.clear();
    _subjects.clear();
    _comments.clear();
    _loaded.clear();
    _loadedEditor.clear();
    _populatedGrade = null;
    _populatedDate = null;
  }

  @override
  void initState() {
    super.initState();
    _selectedGrade = widget.initialGrade;
    final initial = widget.initialDate ?? schoolNow();
    _selectedDate = initial;
    // Monday of the week containing the initial date
    _weekStart = initial.subtract(Duration(days: initial.weekday - 1));
  }

  void _populateFromSlots(
      List<TimetableSlotModel> slots, List<UserModel> teachers) {
    final currentDate = _dateString;
    if (_populatedGrade == _selectedGrade &&
        _populatedDate == currentDate) {
      return;
    }
    _populatedGrade = _selectedGrade;
    _populatedDate = currentDate;

    _loaded.clear();
    _loadedEditor.clear();
    final validIds = teachers.map((t) => t.id).toSet();
    for (final slot in slots.where((s) => s.slotDate == currentDate)) {
      _teacherIds[slot.periodNumber] =
          (slot.teacherId != null && validIds.contains(slot.teacherId))
              ? slot.teacherId
              : null;
      _subjects[slot.periodNumber] =
          slot.isHoliday ? null : slot.subject;
      // On a holiday the comment is its reason, not a note on the period.
      _comments[slot.periodNumber] = slot.isHoliday ? null : slot.comment;
      _loaded[slot.periodNumber] = slot;
      _loadedEditor[slot.periodNumber] = (
        _teacherIds[slot.periodNumber],
        _subjects[slot.periodNumber],
        _comments[slot.periodNumber],
      );
    }
  }

  /// Returns Map<period, Map<teacherId, busyGrade>>
  Map<int, Map<int, int>> _computeBusyTeachers() {
    final busy = <int, Map<int, int>>{};
    for (final grade in ref.read(schoolGradesProvider)) {
      if (grade == _selectedGrade) continue;
      ref.read(teacherTimetableProvider((grade, _dateString))).whenData((slots) {
        for (final slot in slots) {
          if (slot.teacherId == null) continue;
          busy.putIfAbsent(slot.periodNumber, () => {})[slot.teacherId!] = grade;
        }
      });
    }
    return busy;
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final timetableAsync =
        ref.watch(teacherTimetableProvider((_selectedGrade, _dateString)));
    final teachersAsync = ref.watch(teachersListProvider);
    final configAsync = ref.watch(teacherTimetableConfigProvider);

    for (final grade in ref.watch(schoolGradesProvider)) {
      if (grade != _selectedGrade) {
        ref.watch(teacherTimetableProvider((grade, _dateString)));
      }
    }

    final config = configAsync.valueOrNull;
    final periodsPerDay = config?.periodsPerDay ?? 8;
    final periodTimes = <int, (String, String)>{};
    if (config?.periodTimes != null) {
      for (final pt in config!.periodTimes!) {
        final m = pt as Map<String, dynamic>;
        periodTimes[m['period'] as int] =
            (m['start'] as String, m['end'] as String);
      }
    }

    // Date strings that already have at least one slot saved for this grade
    final datesWithTimetable = timetableAsync.valueOrNull
            ?.map((s) => s.slotDate)
            .toSet() ??
        const <String>{};

    final holiday = timetableAsync.valueOrNull
        ?.where((s) => s.slotDate == _dateString && s.isHoliday)
        .firstOrNull;

    // ── Period editor widget (built from async data) ─────────────────────
    Widget periodEditor = timetableAsync.when(
      loading: () => const ShimmerCards(count: 4, cardHeight: 80),
      error: (e, _) => ErrorView(
        error: e,
        onRetry: () => ref.invalidate(teacherTimetableProvider((_selectedGrade, _dateString))),
      ),
      data: (slots) {
        final busyByPeriod = _computeBusyTeachers();
        final existingSlots = slots
            .where((s) => s.slotDate == _dateString)
            .toList()
          ..sort((a, b) => a.periodNumber.compareTo(b.periodNumber));
        final isUpdate = existingSlots.isNotEmpty;
        // A new Sunday timetable can't be saved while Sunday classes are off
        // (the server refuses it). A Sunday saved before that can still be
        // edited or deleted.
        if (_selectedDate.weekday == DateTime.sunday &&
            !(config?.enableWeekends ?? false) &&
            !existingSlots.any((s) => !s.isHoliday)) {
          // Scrollable, so pull-to-refresh still works here.
          return ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(32, 60, 32, 24),
            children: [
              Icon(Icons.event_busy_outlined,
                  size: 40, color: AppColors.textMuted.withValues(alpha: 0.4)),
              const SizedBox(height: 8),
              const Text('Sunday is a day off',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: AppColors.textMuted, fontSize: 13)),
              const SizedBox(height: 16),
              const Text(
                'Your school has Sunday classes turned off. '
                'The admin can turn them on in Timetable Configuration.',
                textAlign: TextAlign.center,
                style: TextStyle(color: AppColors.textMuted, fontSize: 12),
              ),
            ],
          );
        }

        return teachersAsync.when(
          loading: () => const ShimmerList(itemCount: 4),
          error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(teachersListProvider)),
          data: (teachers) {
            _populateFromSlots(slots, teachers);

            // This grade's subjects, narrowed to what the teacher teaches. A
            // teacher who teaches none of them can still be given any.
            final gradeSubjects = subjectNames(
                ref.watch(schoolSubjectsProvider), grade: _selectedGrade);
            final teacherSubjectsMap = <int, List<String>>{
              for (final t in teachers)
                if (gradeSubjects.any((t.teachableSubjects ?? const []).contains))
                  t.id: [
                    for (final s in gradeSubjects)
                      if (t.teachableSubjects!.contains(s)) s
                  ],
            };

            final actionButtons = Padding(
              padding: const EdgeInsets.fromLTRB(0, 8, 0, 16),
              child: Row(
                children: [
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: _saving
                          ? null
                          : () => _saveAll(context, periodsPerDay),
                      icon: _saving
                          ? const SizedBox(
                              height: 18, width: 18,
                              child: CircularProgressIndicator(
                                  strokeWidth: 2, color: Colors.white),
                            )
                          : Icon(isUpdate ? Icons.update : Icons.save_outlined),
                      label: Text(
                        _saving
                            ? 'Saving…'
                            : isUpdate ? 'Update Timetable' : 'Save Timetable',
                        style: TextStyle(fontSize: R.fs(context, 14, min: 12, max: 16)),
                      ),
                      style: FilledButton.styleFrom(
                        backgroundColor: isUpdate ? AppColors.success : null,
                        padding: EdgeInsets.symmetric(
                            vertical: R.sp(context, 14, min: 10, max: 16)),
                      ),
                    ),
                  ),
                  if (isUpdate) ...[
                    const SizedBox(width: 10),
                    FilledButton.icon(
                      onPressed: _saving ? null : () => _confirmDelete(context),
                      icon: Icon(Icons.delete_outline,
                          size: R.fluid(context, 18, min: 16, max: 20)),
                      label: Text('Delete',
                          style: TextStyle(fontSize: R.fs(context, 14, min: 12, max: 16))),
                      style: FilledButton.styleFrom(
                        backgroundColor: AppColors.error,
                        padding: EdgeInsets.symmetric(
                          horizontal: R.sp(context, 16, min: 12, max: 20),
                          vertical: R.sp(context, 14, min: 10, max: 16),
                        ),
                      ),
                    ),
                  ],
                ],
              ),
            );

            return _PeriodList(
              periodsPerDay: periodsPerDay,
              periodTimes: periodTimes,
              teachers: teachers,
              teacherIds: _teacherIds,
              subjects: _subjects,
              comments: _comments,
              busyByPeriod: busyByPeriod,
              teacherSubjectsMap: teacherSubjectsMap,
              gradeSubjects: gradeSubjects,
              footer: actionButtons,
              onTeacherChanged: (p, id) => _edit(() {
                _teacherIds[p] = id;
                if (id != null && teacherSubjectsMap.containsKey(id)) {
                  final allowed = teacherSubjectsMap[id]!;
                  if (_subjects[p] != null && !allowed.contains(_subjects[p])) {
                    _subjects[p] = null;
                  }
                }
              }),
              onSubjectChanged: (p, s) => _edit(() {
                _subjects[p] = s;
                // Default the optional comment to "THEORY" once the slot has
                // a subject; the user can still clear or override it.
                if (s != null &&
                    (_comments[p] == null || _comments[p]!.isEmpty)) {
                  _comments[p] = 'THEORY';
                }
                // ...and goes with the subject, or the period isn't empty.
                if (s == null && _comments[p] == 'THEORY') _comments[p] = null;
              }),
              onCommentChanged: (p, c) =>
                  _edit(() => _comments[p] = c.isEmpty ? null : c),
            );
          },
        );
      },
    );

    // ── Calendar panel widget ────────────────────────────────────────────
    // ── Mobile layout ────────────────────────────────────────────────────
    // Rebuilt when the keyboard shrinks the body, which is when this checks.
    return guardUnsaved(LayoutBuilder(builder: (context, box) => Column(
      children: [
        // While typing a comment, the grade picker and week strip are put
        // away: with them pinned above, an iPhone SE's keyboard left about
        // 45 pt for the period being edited (2026-12-10).
        if (!timetableEditorCramped(context, box.maxHeight)) ...[
        // Grade dropdown
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: DropdownButtonFormField<int>(
            key: ValueKey(_gradeEpoch),
            initialValue: _selectedGrade,
            decoration: const InputDecoration(
              labelText: 'Grade',
              prefixIcon: Icon(Icons.school_outlined, size: 18),
              isDense: true,
              contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            ),
            items: pickableGrades(ref.watch(schoolGradesProvider), keep: _selectedGrade)
                .map((g) => DropdownMenuItem(value: g, child: Text('Grade $g')))
                .toList(),
            onChanged: (g) {
              if (g == null || g == _selectedGrade) return;
              _switchTo(() => _selectedGrade = g);
            },
          ),
        ),
        const SizedBox(height: 4),
        // Week strip
        _WeekStrip(
          weekStart: _weekStart,
          selectedDate: _selectedDate,
          datesWithTimetable: datesWithTimetable,
          onDateSelected: (date) {
            if (DateUtils.isSameDay(date, _selectedDate)) return;
            _switchTo(() {
              _selectedDate = date;
              _weekStart = date.subtract(Duration(days: date.weekday - 1));
            });
          },
          onWeekChanged: (newWeekStart) =>
              setState(() => _weekStart = newWeekStart),
        ),
        const Divider(height: 1),
        ],
        // Selected date label
        Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 7),
          color: AppColors.primary.withValues(alpha: 0.06),
          child: Row(children: [
                  Icon(Icons.calendar_today_outlined, size: 13, color: AppColors.primary),
            const SizedBox(width: 6),
            Expanded(
              child: Text(
                DateFormat('EEE, d MMMM yyyy').format(_selectedDate),
                style: TextStyle(
                    fontSize: 12, fontWeight: FontWeight.w600,
                    color: AppColors.primary),
              ),
            ),
            TextButton.icon(
              onPressed: _saving ? null : () => _markHoliday(context, periodsPerDay),
              icon: const Icon(Icons.beach_access, size: 15),
              label: const Text('Mark Holiday', style: TextStyle(fontSize: 11)),
              style: TextButton.styleFrom(
                foregroundColor: AppColors.accent,
                padding: const EdgeInsets.symmetric(horizontal: 6),
                minimumSize: const Size(0, 32),
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
            ),
          ]),
        ),
        // Nothing else in the editor says so: its fields are just empty.
        if (holiday != null)
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            color: AppColors.warning.withValues(alpha: 0.14),
            child: Text(
              '${holiday.comment?.isNotEmpty == true ? 'Holiday: ${holiday.comment}' : 'Marked as a holiday'}. '
              'Saving a period makes it a school day again.',
              style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textPrimary),
            ),
          ),
        // Period rows
        Expanded(
          child: RefreshIndicator(
            onRefresh: () async {
              ref.invalidate(
                  teacherTimetableProvider((_selectedGrade, _dateString)));
              ref.invalidate(teachersListProvider);
            },
            child: periodEditor,
          ),
        ),
      ],
    )));
  }

  Future<void> _markHoliday(BuildContext context, int periodsPerDay) async {
    if (_saving) return;
    final dateLabel = DateFormat('d MMM yyyy').format(_selectedDate);
    final reasonCtrl = TextEditingController();
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (ctx) => AlertDialog(
        title: const Text('Mark as Holiday'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Mark Grade $_selectedGrade as a holiday on $dateLabel? '
              'Any periods already entered for this day will be replaced.',
              style: const TextStyle(fontSize: 13, height: 1.35),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: reasonCtrl,
              maxLength: 100,
              inputFormatters: const [CodePointLimit(100)],
              buildCounter: codePointCounter(() => reasonCtrl.text, 100),
              decoration: const InputDecoration(
                labelText: 'Reason (optional)',
                hintText: 'e.g. Diwali, Sports Day',
                isDense: true,
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton.icon(
            onPressed: () => Navigator.pop(ctx, true),
            icon: const Icon(Icons.beach_access, size: 16),
            label: const Text('Mark Holiday'),
            style: FilledButton.styleFrom(backgroundColor: AppColors.accent),
          ),
        ],
      ),
    );
    if (confirmed != true || !context.mounted) return;

    final reason = reasonCtrl.text.trim();
    setState(() => _saving = true);
    try {
      final api = ref.read(apiClientProvider);
      // Replace whatever was there with a single full-day holiday marker.
      await api.deleteTimetable(_selectedGrade, _dateString);
      await api.createTimetableSlot({
        'grade': _selectedGrade,
        'slot_date': _dateString,
        'period_number': 1,
        'subject': '',
        'is_holiday': true,
        if (reason.isNotEmpty) 'comment': reason,
      });
      ref.invalidate(teacherTimetableProvider((_selectedGrade, _dateString)));
      ref.invalidate(myTimetableProvider);
      ref.invalidate(teacherTodayWorkflowProvider);
      ref.invalidate(teacherDashboardSummaryProvider);
      // Clear the in-memory editor so it doesn't re-save old periods.
      if (mounted) _edit(_resetEditor);
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(
              'Holiday set — Grade $_selectedGrade · $dateLabel'),
          backgroundColor: AppColors.success,
          duration: const Duration(seconds: 3),
        ));
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Error: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _confirmDelete(BuildContext context) async {
    if (_saving) return;
    final dateLabel = DateFormat('d MMM yyyy').format(_selectedDate);
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Delete Timetable'),
        content: Text(
            'Delete the entire timetable for Grade $_selectedGrade on $dateLabel?\n\nThis cannot be undone.'),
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
    if (confirmed != true || !context.mounted) return;

    setState(() => _saving = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.deleteTimetable(_selectedGrade, _dateString);
      ref.invalidate(teacherTimetableProvider((_selectedGrade, _dateString)));
      ref.invalidate(myTimetableProvider);
      ref.invalidate(teacherDashboardSummaryProvider);
      // Clear form
      if (mounted) _edit(_resetEditor);
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(
              'Timetable deleted — Grade $_selectedGrade · $dateLabel'),
          backgroundColor: AppColors.error,
          duration: const Duration(seconds: 3),
        ));
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Error: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _saveAll(BuildContext context, int periodsPerDay) async {
    if (_saving) return;
    final allPeriods = List.generate(periodsPerDay, (i) => i + 1);
    // A period is worth saving if it has a subject, teacher, or comment
    final hasAny = allPeriods.any((p) {
      final hasSubject = _subjects[p] != null && _subjects[p]!.isNotEmpty;
      final hasTeacher = _teacherIds[p] != null;
      final hasComment = _comments[p] != null && _comments[p]!.isNotEmpty;
      return hasSubject || hasTeacher || hasComment;
    });
    // Emptying the day's last period is a change worth saving too.
    if (!hasAny && !hasUnsavedChanges) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
            content: Text('Please fill in at least one period.')),
      );
      return;
    }

    setState(() => _saving = true);
    final api = ref.read(apiClientProvider);
    // Periods someone else changed while this teacher was editing (#39).
    final changedElsewhere = <int>[];
    try {
      for (final p in allPeriods) {
        final subject = _subjects[p];
        final teacherId = _teacherIds[p];
        final comment = _comments[p];
        final hasSubject = subject != null && subject.isNotEmpty;
        final hasTeacher = teacherId != null;
        final hasComment = comment != null && comment.isNotEmpty;
        // Untouched periods aren't re-sent, so two teachers editing
        // different periods of the same day don't collide.
        if (!_periodChanged(p)) continue;
        try {
          if (!hasSubject && !hasTeacher && !hasComment) {
            // Set back to None: take it off the day. It was skipped, so the
            // period stayed while the app said "saved" (2026-12-19).
            await api.clearTimetablePeriod({
              'grade': _selectedGrade,
              'slot_date': _dateString,
              'period_number': p,
              'expected': TimetableSlotModel.snapshotOf(_loaded[p]),
            });
            _loaded.remove(p);
            _loadedEditor.remove(p);
            continue;
          }
          final saved = await api.createTimetableSlot({
            'grade': _selectedGrade,
            'slot_date': _dateString,
            'period_number': p,
            'subject': hasSubject ? subject : '',
            if (hasTeacher) 'teacher_id': teacherId,
            'is_holiday': false,
            if (hasComment) 'comment': comment,
            'expected': TimetableSlotModel.snapshotOf(_loaded[p]),
          });
          // The saved row is the new baseline for this period.
          _loaded[p] = TimetableSlotModel.fromJson(saved);
          _loadedEditor[p] = (teacherId, subject, comment);
        } on DioException catch (e) {
          final detail = e.response?.data is Map
              ? (e.response!.data as Map)['detail']
              : null;
          if (e.response?.statusCode == 409 &&
              detail is Map &&
              detail['code'] == 'timetable_slot_changed') {
            changedElsewhere.add(p);
            // Show their version of this period instead of ours.
            final current = detail['current'] as Map<String, dynamic>?;
            final slot =
                current == null ? null : TimetableSlotModel.fromJson(current);
            setState(() {
              _teacherIds[p] = slot?.teacherId;
              _subjects[p] = slot == null || slot.isHoliday ? null : slot.subject;
              _comments[p] = slot == null || slot.isHoliday ? null : slot.comment;
              if (slot == null) {
                _loaded.remove(p);
                _loadedEditor.remove(p);
              } else {
                _loaded[p] = slot;
                _loadedEditor[p] = (_teacherIds[p], _subjects[p], _comments[p]);
              }
            });
            continue;
          }
          rethrow;
        }
      }
      ref.invalidate(teacherTimetableProvider((_selectedGrade, _dateString)));
      ref.invalidate(myTimetableProvider);
      ref.invalidate(teacherTodayWorkflowProvider);
      // The teacher dashboard's "Today's Timetable" reads from the summary
      // (summary['my_timetable']), so it must be invalidated too — otherwise
      // the dashboard shows stale slots until a manual refresh.
      ref.invalidate(teacherDashboardSummaryProvider);
      if (context.mounted && changedElsewhere.isNotEmpty) {
        final which = changedElsewhere.length == 1
            ? 'Period ${changedElsewhere.single} was'
            : 'Periods ${changedElsewhere.join(', ')} were';
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              '$which changed by someone else while you were editing, so '
              "your change wasn't saved. It now shows their version — "
              'edit it again if needed.',
            ),
            backgroundColor: AppColors.warning,
            duration: const Duration(seconds: 8),
          ),
        );
      } else if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Timetable saved — Grade $_selectedGrade · ${DateFormat('d MMM yyyy').format(_selectedDate)}',
            ),
            backgroundColor: AppColors.success,
            duration: const Duration(seconds: 4),
          ),
        );
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error,
          ),
        );
      }
    } finally {
      if (mounted) _edit(() => _saving = false);
    }
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// FULL TIMETABLE TAB
// ══════════════════════════════════════════════════════════════════════════════

class _FullTimetableTab extends ConsumerStatefulWidget {
  final void Function(int grade, DateTime date) onEditTimetable;
  const _FullTimetableTab({required this.onEditTimetable});

  @override
  ConsumerState<_FullTimetableTab> createState() => _FullTimetableTabState();
}

class _FullTimetableTabState extends ConsumerState<_FullTimetableTab> {
  late DateTime _selectedDate;
  late DateTime _weekStart;

  String get _dateString => DateFormat('yyyy-MM-dd').format(_selectedDate);

  @override
  void initState() {
    super.initState();
    final now = schoolNow();
    // Saturday is a working day at our school; only Sunday (weekday 7) jumps
    // forward to Monday.
    _selectedDate = now.weekday == DateTime.sunday
        ? now.add(const Duration(days: 1))
        : now;
    _weekStart = _selectedDate.subtract(Duration(days: _selectedDate.weekday - 1));
  }

  @override
  Widget build(BuildContext context) {
    final configAsync = ref.watch(teacherTimetableConfigProvider);
    final config = configAsync.valueOrNull;
    final periodTimes = <int, (String, String)>{};
    if (config?.periodTimes != null) {
      for (final pt in config!.periodTimes!) {
        final m = pt as Map<String, dynamic>;
        periodTimes[m['period'] as int] =
            (m['start'] as String, m['end'] as String);
      }
    }

    final today = schoolNow();
    final isToday = _selectedDate.year == today.year &&
        _selectedDate.month == today.month &&
        _selectedDate.day == today.day;

    final gradeList = ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 24),
      children: ref.watch(schoolGradesProvider)
          .map((grade) => _GradeSection(
                grade: grade,
                dateString: _dateString,
                selectedDate: _selectedDate,
                periodTimes: periodTimes,
                onEditTimetable: widget.onEditTimetable,
              ))
          .toList(),
    );

    // ── Mobile layout ─────────────────────────────────────────────────────
    return Column(
      children: [
        _WeekStrip(
          weekStart: _weekStart,
          selectedDate: _selectedDate,
          datesWithTimetable: const {},
          onDateSelected: (date) => setState(() => _selectedDate = date),
          onWeekChanged: (newWeekStart) => setState(() => _weekStart = newWeekStart),
        ),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 7),
          color: AppColors.primary.withValues(alpha: 0.06),
          child: Row(children: [
                  Icon(Icons.calendar_today_outlined, size: 13, color: AppColors.primary),
            const SizedBox(width: 6),
            Text(
              DateFormat('EEE, d MMMM yyyy').format(_selectedDate),
              style:       TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.primary),
            ),
            if (isToday) ...[
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(color: AppColors.accent, borderRadius: BorderRadius.circular(20)),
                child: const Text('TODAY', style: TextStyle(fontSize: 9, color: Colors.white, fontWeight: FontWeight.bold, letterSpacing: 1)),
              ),
            ],
          ]),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: () async {
              ref.invalidate(teacherTimetableConfigProvider);
              for (final grade in ref.watch(schoolGradesProvider)) {
                ref.invalidate(
                    teacherTimetableProvider((grade, _dateString)));
              }
            },
            child: gradeList,
          ),
        ),
      ],
    );
  }
}

// ─── Grade section for Full Timetable tab ─────────────────────────────────────

class _GradeSection extends ConsumerStatefulWidget {
  final int grade;
  final String dateString;
  final DateTime selectedDate;
  final Map<int, (String, String)> periodTimes;
  final void Function(int grade, DateTime date) onEditTimetable;

  const _GradeSection({
    required this.grade,
    required this.dateString,
    required this.selectedDate,
    required this.periodTimes,
    required this.onEditTimetable,
  });

  @override
  ConsumerState<_GradeSection> createState() => _GradeSectionState();
}

class _GradeSectionState extends ConsumerState<_GradeSection> {
  bool _deleting = false;

  Future<void> _confirmDelete(BuildContext context) async {
    if (_deleting) return;
    final dateLabel = DateFormat('d MMM yyyy').format(widget.selectedDate);
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Delete Timetable'),
        content: Text(
            'Delete the entire timetable for Grade ${widget.grade} on $dateLabel?\n\nThis cannot be undone.'),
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
    if (confirmed != true || !context.mounted) return;

    setState(() => _deleting = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.deleteTimetable(widget.grade, widget.dateString);
      ref.invalidate(teacherTimetableProvider((widget.grade, widget.dateString)));
      ref.invalidate(myTimetableProvider);
      ref.invalidate(teacherDashboardSummaryProvider);
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Timetable deleted — Grade ${widget.grade} · $dateLabel'),
          backgroundColor: AppColors.error,
          duration: const Duration(seconds: 3),
        ));
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Error: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _deleting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final timetableAsync =
        ref.watch(teacherTimetableProvider((widget.grade, widget.dateString)));

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Grade header
        Container(
          margin: const EdgeInsets.only(top: 10, bottom: 6),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
          decoration: BoxDecoration(
            color: AppColors.secondary.withValues(alpha: 0.12),
            borderRadius: BorderRadius.circular(10),
          ),
          child: Row(
            children: [
                    Icon(Icons.school_outlined,
                  size: 16, color: AppColors.secondary),
              const SizedBox(width: 8),
              Text(
                'Grade ${widget.grade}',
                style:       TextStyle(
                  fontWeight: FontWeight.bold,
                  fontSize: 14,
                  color: AppColors.secondaryText,
                ),
              ),
            ],
          ),
        ),

        timetableAsync.when(
          loading: () => const ShimmerCards(count: 3, cardHeight: 64),
          error: (e, _) => Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text('Error loading Grade ${widget.grade}',
                style:
                    const TextStyle(color: AppColors.error, fontSize: 12)),
          ),
          data: (slots) {
            final daySlots = slots
                .where((s) => s.slotDate == widget.dateString)
                .toList()
              ..sort((a, b) => a.periodNumber.compareTo(b.periodNumber));

            if (daySlots.isEmpty) {
              return Container(
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.symmetric(
                    horizontal: 14, vertical: 14),
                decoration: mindForgeCardDecoration(),
                child: Row(
                  children: [
                    Icon(Icons.event_busy_outlined,
                        size: 18,
                        color: AppColors.textMuted.withValues(alpha: 0.5)),
                    const SizedBox(width: 10),
                    const Text('No classes scheduled',
                        style: TextStyle(
                            color: AppColors.textMuted, fontSize: 13)),
                  ],
                ),
              );
            }

            final holidayReason = fullDayHolidayReason(daySlots);
            return Column(
              children: [
                // A whole-day holiday is one marker row on period 1; as a
                // period tile it read "P1 · Holiday", as if only P1 were off
                // (2026-12-10). Shown like the dashboards show it.
                if (holidayReason != null)
                  HolidayBanner(
                      reason: holidayReason,
                      margin: const EdgeInsets.only(bottom: 8))
                else
                // Period tiles
                ...daySlots.map((slot) {
                  final times = widget.periodTimes[slot.periodNumber];
                  return Container(
                    margin: const EdgeInsets.only(bottom: 6),
                    decoration: mindForgeCardDecoration(),
                    child: ListTile(
                      dense: true,
                      contentPadding: const EdgeInsets.symmetric(
                          horizontal: 12, vertical: 4),
                      leading: CircleAvatar(
                        radius: 16,
                        backgroundColor:
                            AppColors.primary.withValues(alpha: 0.12),
                        child: Text('P${slot.periodNumber}',
                            style:       TextStyle(
                                fontSize: 10,
                                fontWeight: FontWeight.bold,
                                color: AppColors.primary)),
                      ),
                      title: Text(
                        slot.isHoliday
                            ? 'Holiday'
                            : (slot.subject?.isNotEmpty == true
                                ? slot.subject!
                                : slot.teacherUsername ?? 'Period ${slot.periodNumber}'),
                        style: const TextStyle(
                            fontWeight: FontWeight.w600, fontSize: 13),
                      ),
                      subtitle: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (!slot.isHoliday)
                            Row(children: [
                              const Icon(Icons.person_outline,
                                  size: 11, color: AppColors.textMuted),
                              const SizedBox(width: 3),
                              Text(slot.teacherUsername ?? noTeacherLabel,
                                  style: TextStyle(
                                      fontSize: 11,
                                      color: AppColors.textMuted,
                                      fontStyle: isUnassignedSlot(slot)
                                          ? FontStyle.italic
                                          : FontStyle.normal)),
                            ]),
                          if (times != null)
                            Row(children: [
                              const Icon(Icons.schedule,
                                  size: 11, color: AppColors.textMuted),
                              const SizedBox(width: 3),
                              Text('${times.$1}  –  ${times.$2}',
                                  style: const TextStyle(
                                      fontSize: 11,
                                      color: AppColors.textMuted)),
                            ]),
                          if (slot.comment != null && slot.comment!.isNotEmpty)
                            Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                              const Icon(Icons.comment_outlined,
                                  size: 11, color: AppColors.textMuted),
                              const SizedBox(width: 3),
                              Expanded(
                                // The whole comment, as on My Timetable.
                                child: Text(slot.comment!,
                                    style: const TextStyle(
                                        fontSize: 11,
                                        color: AppColors.textMuted,
                                        fontStyle: FontStyle.italic)),
                              ),
                            ]),
                        ],
                      ),
                      trailing: Icon(
                        slot.isHoliday
                            ? Icons.beach_access
                            : Icons.book_outlined,
                        color: AppColors.primary.withValues(alpha: 0.6),
                        size: 18,
                      ),
                    ),
                  );
                }),

                // Edit + Delete buttons
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Row(
                    children: [
                      Expanded(
                        child: FilledButton.icon(
                          icon: const Icon(Icons.edit, size: 16),
                          label: Text('Update Grade ${widget.grade}'),
                          style: FilledButton.styleFrom(
                            backgroundColor: AppColors.success,
                          ),
                          onPressed: _deleting
                              ? null
                              : () => widget.onEditTimetable(
                                  widget.grade, widget.selectedDate),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton.icon(
                        icon: _deleting
                            ? const SizedBox(
                                width: 14,
                                height: 14,
                                child: CircularProgressIndicator(
                                    strokeWidth: 2, color: Colors.white),
                              )
                            : const Icon(Icons.delete_outline, size: 16),
                        label: const Text('Delete'),
                        style: FilledButton.styleFrom(
                          backgroundColor: AppColors.error,
                        ),
                        onPressed:
                            _deleting ? null : () => _confirmDelete(context),
                      ),
                    ],
                  ),
                ),
              ],
            );
          },
        ),
      ],
    );
  }
}
// ─── Period list (unchanged logic) ───────────────────────────────────────────

class _PeriodList extends StatelessWidget {
  final int periodsPerDay;
  final Map<int, (String, String)> periodTimes;
  final List<UserModel> teachers;
  final Map<int, int?> teacherIds;
  final Map<int, String?> subjects;
  final Map<int, String?> comments;
  final Map<int, Map<int, int>> busyByPeriod; // period → {teacherId: busyGrade}
  final Map<int, List<String>> teacherSubjectsMap;
  final List<String> gradeSubjects;
  final Widget? footer;
  final void Function(int, int?) onTeacherChanged;
  final void Function(int, String?) onSubjectChanged;
  final void Function(int, String) onCommentChanged;

  const _PeriodList({
    required this.periodsPerDay,
    required this.periodTimes,
    required this.teachers,
    required this.teacherIds,
    required this.subjects,
    required this.comments,
    required this.busyByPeriod,
    required this.teacherSubjectsMap,
    required this.gradeSubjects,
    this.footer,
    required this.onTeacherChanged,
    required this.onSubjectChanged,
    required this.onCommentChanged,
  });

  @override
  Widget build(BuildContext context) {
    final periods = List.generate(periodsPerDay, (i) => i + 1);
    final hasFooter = footer != null;

    return ListView.builder(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.symmetric(horizontal: 16),
      itemCount: periods.length + (hasFooter ? 1 : 0),
      itemBuilder: (ctx, index) {
        // Footer as last item
        if (hasFooter && index == periods.length) return footer!;

        final period = periods[index];
        final selectedTeacherId = teacherIds[period];
        final allowedSubjects =
            selectedTeacherId != null &&
                    teacherSubjectsMap.containsKey(selectedTeacherId)
                ? teacherSubjectsMap[selectedTeacherId]!
                : gradeSubjects;
        // A saved subject outside this teacher's list read "None".
        final current = subjects[period];
        return _PeriodRow(
          period: period,
          timeRange: periodTimes[period],
          teachers: teachers,
          busyTeacherGrades: busyByPeriod[period] ?? {},
          selectedTeacherId: selectedTeacherId,
          selectedSubject: subjects[period],
          comment: comments[period],
          allowedSubjects: [
            if (current != null &&
                current.isNotEmpty &&
                !allowedSubjects.contains(current))
              current,
            ...allowedSubjects,
          ],
          onTeacherChanged: (id) => onTeacherChanged(period, id),
          onSubjectChanged: (s) => onSubjectChanged(period, s),
          onCommentChanged: (c) => onCommentChanged(period, c),
        );
      },
    );
  }
}

// ─── Single period row ────────────────────────────────────────────────────────

class _PeriodRow extends StatefulWidget {
  final int period;
  final (String, String)? timeRange;
  final List<UserModel> teachers;
  final Map<int, int> busyTeacherGrades; // teacherId → busyGrade
  final int? selectedTeacherId;
  final String? selectedSubject;
  final String? comment;
  final List<String> allowedSubjects;
  final void Function(int?) onTeacherChanged;
  final void Function(String?) onSubjectChanged;
  final void Function(String) onCommentChanged;

  const _PeriodRow({
    required this.period,
    required this.timeRange,
    required this.teachers,
    required this.busyTeacherGrades,
    required this.selectedTeacherId,
    required this.selectedSubject,
    this.comment,
    required this.allowedSubjects,
    required this.onTeacherChanged,
    required this.onSubjectChanged,
    required this.onCommentChanged,
  });

  @override
  State<_PeriodRow> createState() => _PeriodRowState();
}

class _PeriodRowState extends State<_PeriodRow> {
  late final TextEditingController _commentCtrl;

  @override
  void initState() {
    super.initState();
    _commentCtrl = TextEditingController(text: widget.comment ?? '');
  }

  @override
  void didUpdateWidget(_PeriodRow oldWidget) {
    super.didUpdateWidget(oldWidget);
    // Sync the controller when the parent updates the comment from outside
    // (e.g. the auto-"THEORY" default fires after a subject is picked, or an
    // existing slot is loaded). Skip when the value matches what the user
    // just typed, so we don't fight their cursor.
    final external = widget.comment ?? '';
    if (external != _commentCtrl.text) {
      _commentCtrl.text = external;
    }
  }

  @override
  void dispose() {
    _commentCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final period = widget.period;
    final timeRange = widget.timeRange;
    final teachers = widget.teachers;
    final busyTeacherGrades = widget.busyTeacherGrades;
    final selectedTeacherId = widget.selectedTeacherId;
    final selectedSubject = widget.selectedSubject;
    final allowedSubjects = widget.allowedSubjects;
    final onTeacherChanged = widget.onTeacherChanged;
    final onSubjectChanged = widget.onSubjectChanged;
    final onCommentChanged = widget.onCommentChanged;
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(14),
      decoration: mindForgeCardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Period badge + time header
          Row(
            children: [
              CircleAvatar(
                radius: 18,
                backgroundColor: AppColors.primary.withValues(alpha: 0.15),
                child: Text('P$period',
                    style:       TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.bold,
                        color: AppColors.primary)),
              ),
              if (timeRange != null) ...[
                const SizedBox(width: 10),
                Text(
                  '${timeRange.$1}  –  ${timeRange.$2}',
                  style: const TextStyle(
                      fontSize: 13, color: AppColors.textMuted),
                ),
              ],
            ],
          ),
          const SizedBox(height: 12),

          // Teacher dropdown — full width
          DropdownButtonFormField<int?>(
            initialValue: selectedTeacherId,
            decoration: const InputDecoration(
              labelText: 'Teacher',
              isDense: true,
              contentPadding:
                  EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            ),
            isExpanded: true,
            items: [
              const DropdownMenuItem<int?>(
                  value: null, child: Text('— None —')),
              ...teachers.map((t) {
                final busyGrade = busyTeacherGrades[t.id];
                final busy = busyGrade != null;
                return DropdownMenuItem<int?>(
                  value: t.id,
                  enabled: !busy,
                  child: Text(
                    busy
                        ? '${t.username}  (Busy: Grade $busyGrade)'
                        : t.username,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: busy ? Colors.grey : null),
                  ),
                );
              }),
            ],
            onChanged: onTeacherChanged,
          ),
          const SizedBox(height: 10),

          // Subject dropdown — full width
          DropdownButtonFormField<String?>(
            initialValue: selectedSubject != null &&
                    allowedSubjects.contains(selectedSubject)
                ? selectedSubject
                : null,
            decoration: const InputDecoration(
              labelText: 'Subject',
              isDense: true,
              contentPadding:
                  EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            ),
            isExpanded: true,
            items: [
              const DropdownMenuItem<String?>(
                  value: null, child: Text('— None —')),
              ...allowedSubjects.map((s) => DropdownMenuItem<String?>(
                    value: s,
                    child: Text(s, overflow: TextOverflow.ellipsis),
                  )),
            ],
            onChanged: onSubjectChanged,
          ),
          const SizedBox(height: 10),

          // Comment text field — controller-backed so that the parent's
          // auto-"THEORY" default visibly updates the field.
          TextFormField(
            controller: _commentCtrl,
            decoration: const InputDecoration(
              labelText: 'Comment (optional)',
              hintText: 'e.g. Bring textbook, Test today…',
              isDense: true,
              contentPadding:
                  EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            ),
            maxLength: 300,
            inputFormatters: const [CodePointLimit(300)],
            buildCounter: codePointCounter(() => _commentCtrl.text, 300),
            onChanged: onCommentChanged,
          ),
        ],
      ),
    );
  }
}

// ─── Week Strip ───────────────────────────────────────────────────────────────

/// The month heading of a Monday-to-Sunday week. A week across two months
/// names both: it took Monday's, so 3 December was headed "November 2026".
String weekMonthLabel(DateTime monday) {
  final sunday = DateTime(monday.year, monday.month, monday.day + 6);
  if (monday.month == sunday.month) return DateFormat('MMMM yyyy').format(monday);
  final from = DateFormat(monday.year == sunday.year ? 'MMM' : 'MMM yyyy').format(monday);
  return '$from – ${DateFormat('MMM yyyy').format(sunday)}';
}

class _WeekStrip extends StatelessWidget {
  final DateTime weekStart; // always a Monday
  final DateTime selectedDate;
  final Set<String> datesWithTimetable;
  final void Function(DateTime) onDateSelected;
  final void Function(DateTime) onWeekChanged;

  const _WeekStrip({
    required this.weekStart,
    required this.selectedDate,
    required this.datesWithTimetable,
    required this.onDateSelected,
    required this.onWeekChanged,
  });

  @override
  Widget build(BuildContext context) {
    final today = schoolNow();
    final days = List.generate(7, (i) => weekStart.add(Duration(days: i)));
    final monthLabel = weekMonthLabel(weekStart);

    return Container(
      color: Colors.white,
      padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          // Month label + prev/next arrows
          Row(
            children: [
              IconButton(
                tooltip: 'Previous week',
                icon: const Icon(Icons.chevron_left, size: 16),
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(minWidth: 26, minHeight: 26),
                onPressed: () =>
                    onWeekChanged(weekStart.subtract(const Duration(days: 7))),
              ),
              Expanded(
                child: Text(
                  monthLabel,
                  textAlign: TextAlign.center,
                  style:       TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: AppColors.primary,
                  ),
                ),
              ),
              IconButton(
                tooltip: 'Next week',
                icon: const Icon(Icons.chevron_right, size: 16),
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(minWidth: 26, minHeight: 26),
                onPressed: () =>
                    onWeekChanged(weekStart.add(const Duration(days: 7))),
              ),
            ],
          ),
          const SizedBox(height: 2),
          // Day cells
          Row(
            children: days.map((date) {
              final isSelected = date.year == selectedDate.year &&
                  date.month == selectedDate.month &&
                  date.day == selectedDate.day;
              final isToday = date.year == today.year &&
                  date.month == today.month &&
                  date.day == today.day;
              final dateStr = DateFormat('yyyy-MM-dd').format(date);
              final hasTimetable = datesWithTimetable.contains(dateStr);
              // Saturday is a working day; only Sunday is treated as weekend
              // for visual styling in the calendar row.
              final isWeekend = date.weekday == DateTime.sunday;

              return Expanded(
                child: Semantics(button: true, selected: isSelected, label: calendarDayLabel(date, today: isToday, selected: isSelected, status: hasTimetable ? 'timetable entered' : null), excludeSemantics: true, onTap: () => onDateSelected(date), child: GestureDetector(
                  onTap: () => onDateSelected(date),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        DateFormat('E').format(date)[0],
                        style: TextStyle(
                          fontSize: 9,
                          fontWeight: FontWeight.w600,
                          color: isWeekend
                              ? AppColors.error.withValues(alpha: 0.7)
                              : AppColors.textMuted,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Container(
                        width: 26,
                        height: 26,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: isSelected
                              ? AppColors.primary
                              : isToday
                                  ? AppColors.primary.withValues(alpha: 0.12)
                                  : Colors.transparent,
                        ),
                        child: Center(
                          child: Text(
                            '${date.day}',
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                              color: isSelected
                                  ? Colors.white
                                  : isToday
                                      ? AppColors.primary
                                      : AppColors.textPrimary,
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: 2),
                      // Dot if timetable exists
                      Container(
                        width: 4,
                        height: 4,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: hasTimetable
                              ? (isSelected
                                  ? Colors.white
                                  : AppColors.accent)
                              : Colors.transparent,
                        ),
                      ),
                    ],
                  ),
                )),
              );
            }).toList(),
          ),
          const SizedBox(height: 2),
        ],
      ),
    );
  }
}

/// Whether the timetable editor should put its pickers away: the keyboard
/// is up and they'd leave the periods too little room. The Scaffold hides the
/// keyboard from its body's MediaQuery, so this asks the view.
bool timetableEditorCramped(BuildContext context, double height) =>
    View.of(context).viewInsets.bottom > 0 && height < 420;
