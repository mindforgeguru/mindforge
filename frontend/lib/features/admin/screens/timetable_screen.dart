import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/utils/unsaved_guard.dart';
import '../../../core/api/api_client.dart';
import '../../../core/providers/school_grades_provider.dart';
import '../../../core/providers/school_logo_provider.dart';
import '../../../core/utils/constants.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/confirm_dialog.dart';
import '../../../core/widgets/error_view.dart';
import '../providers/admin_provider.dart';
import '../widgets/admin_scaffold.dart';
import '../../../core/widgets/school_logo.dart';
import '../../../core/utils/api_error.dart';
import '../../../core/widgets/squash_switch.dart';
import '../../../core/widgets/hold_to_confirm_button.dart';
import '../widgets/subjects_card.dart';

/// The timing pre-filled for a period that follows one ending at
/// [previousEnd], or for the first period of the day when there is none.
/// A period starts when the one before it ends; the admin adds any breaks.
({TimeOfDay start, TimeOfDay end}) defaultPeriodAfter(TimeOfDay? previousEnd) {
  const periodMinutes = 45;
  final start = previousEnd ?? const TimeOfDay(hour: 9, minute: 0);
  final endMinutes = start.hour * 60 + start.minute + periodMinutes;
  return (
    start: start,
    end: TimeOfDay(hour: (endMinutes ~/ 60) % 24, minute: endMinutes % 60),
  );
}

class AdminTimetableScreen extends ConsumerStatefulWidget {
  const AdminTimetableScreen({super.key});

  @override
  ConsumerState<AdminTimetableScreen> createState() =>
      _AdminTimetableScreenState();
}

class _AdminTimetableScreenState extends ConsumerState<AdminTimetableScreen>
    with UnsavedChangesGuard {
  int _periodsPerDay = 6;
  bool _enableWeekends = false;
  // List of {start: TimeOfDay, end: TimeOfDay} for each period
  List<_PeriodTime> _periodTimes = [];
  bool _initialized = false;
  bool _saving = false;
  // The form as loaded or last saved, to warn before edits are dropped.
  String? _savedSnapshot;
  // Periods a day as loaded or last saved: lowering it deletes lessons.
  int? _savedPeriods;

  String get _snapshot => '$_periodsPerDay|$_enableWeekends|'
      '${_periodTimes.map((p) => '${_formatTime(p.start)}-${_formatTime(p.end)}').join(',')}';

  @override
  bool get hasUnsavedChanges =>
      _savedSnapshot != null && _snapshot != _savedSnapshot;

  @override
  String get unsavedMessage =>
      "The timetable settings you changed haven't been saved yet.";

  void _initFromConfig(dynamic config) {
    if (_initialized) return;
    if (config != null) {
      _periodsPerDay = config.periodsPerDay;
      _enableWeekends = config.enableWeekends;
      if (config.periodTimes != null && config.periodTimes.isNotEmpty) {
        _periodTimes = (config.periodTimes as List).map((e) {
          return _PeriodTime(
            start: _parseTime(e['start'] ?? '09:00'),
            end: _parseTime(e['end'] ?? '09:45'),
          );
        }).toList();
      }
    }
    _syncPeriodTimes();
    _initialized = true;
    _savedSnapshot = _snapshot;
    _savedPeriods = config?.periodsPerDay;
  }

  // Times of periods the slider has taken off, last one first. Sliding from 8
  // to 7 and back used to bring period 8 back at a default time, replacing
  // the one the school had set (QA 2026-12-19).
  final List<_PeriodTime> _removedTimes = [];

  void _syncPeriodTimes() {
    while (_periodTimes.length < _periodsPerDay) {
      if (_removedTimes.isNotEmpty) {
        _periodTimes.add(_removedTimes.removeLast());
        continue;
      }
      final next = defaultPeriodAfter(
          _periodTimes.isNotEmpty ? _periodTimes.last.end : null);
      _periodTimes.add(_PeriodTime(start: next.start, end: next.end));
    }
    while (_periodTimes.length > _periodsPerDay) {
      _removedTimes.add(_periodTimes.removeLast());
    }
  }

  TimeOfDay _parseTime(String s) {
    final parts = s.split(':');
    return TimeOfDay(
        hour: int.tryParse(parts[0]) ?? 9,
        minute: int.tryParse(parts[1]) ?? 0);
  }

  String _formatTime(TimeOfDay t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  Future<void> _pickTime(int periodIndex, bool isStart) async {
    final current = isStart
        ? _periodTimes[periodIndex].start
        : _periodTimes[periodIndex].end;
    final picked = await showTimePicker(
      context: context,
      initialTime: current,
      builder: (ctx, child) => MediaQuery(
        data: MediaQuery.of(ctx).copyWith(alwaysUse24HourFormat: true),
        child: child!,
      ),
    );
    if (picked == null || !mounted) return;
    setState(() {
      if (isStart) {
        _periodTimes[periodIndex] =
            _PeriodTime(start: picked, end: _periodTimes[periodIndex].end);
      } else {
        _periodTimes[periodIndex] =
            _PeriodTime(start: _periodTimes[periodIndex].start, end: picked);
      }
    });
  }

  Future<void> _clearAllSlots({int? grade}) async {
    final label = grade != null ? 'Grade $grade timetable slots' : 'ALL timetable slots';
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (ctx) => AlertDialog(
        title: const Text('Confirm Delete'),
        content: Text('This will permanently delete $label. Continue?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          HoldToConfirmButton(
            label: 'Delete',
            onConfirmed: () => Navigator.pop(ctx, true),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      final api = ref.read(apiClientProvider);
      await api.clearTimetableSlots(grade: grade);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('$label cleared successfully.'),
          backgroundColor: AppColors.success,
        ));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Failed: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    }
  }

  Future<void> _save() async {
    if (_saving) return;
    // Validate: each period end must be after start
    for (int i = 0; i < _periodTimes.length; i++) {
      final pt = _periodTimes[i];
      final startMins = pt.start.hour * 60 + pt.start.minute;
      final endMins = pt.end.hour * 60 + pt.end.minute;
      if (endMins <= startMins) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Period ${i + 1}: end time must be after start time.'),
          backgroundColor: AppColors.error,
        ));
        return;
      }
      // Periods may not overlap (the server refuses it too).
      if (i > 0) {
        final prev = _periodTimes[i - 1];
        final prevEnd = prev.end.hour * 60 + prev.end.minute;
        if (startMins < prevEnd) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Period ${i + 1} starts before period $i ends.'),
            backgroundColor: AppColors.error,
          ));
          return;
        }
      }
    }

    final was = _savedPeriods;
    if (was != null && _periodsPerDay < was) {
      final dropped = _periodsPerDay + 1 == was
          ? 'Period $was'
          : 'Periods ${_periodsPerDay + 1}–$was';
      final ok = await showDialog<bool>(
        context: context,
        useRootNavigator: false,
        builder: (ctx) => AlertDialog(
          title: Text('Cut the day to $_periodsPerDay periods?'),
          content: Text(
              '$dropped will be removed from today and every upcoming day, '
              'for every grade, along with any lessons already planned then. '
              'Past days are kept.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            HoldToConfirmButton(
              label: 'Remove periods',
              onConfirmed: () => Navigator.pop(ctx, true),
            ),
          ],
        ),
      );
      if (ok != true || !mounted) return;
    }

    setState(() => _saving = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.updateTimetableConfig({
        'periods_per_day': _periodsPerDay,
        'enable_weekends': _enableWeekends,
        'period_times': _periodTimes
            .asMap()
            .entries
            .map((e) => {
                  'period': e.key + 1,
                  'start': _formatTime(e.value.start),
                  'end': _formatTime(e.value.end),
                })
            .toList(),
      });
      ref.invalidate(timetableConfigProvider);
      _savedSnapshot = _snapshot;
      _savedPeriods = _periodsPerDay;
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Timetable configuration saved!'),
          backgroundColor: AppColors.success,
        ));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Save failed: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final configAsync = ref.watch(timetableConfigProvider);

    return guardUnsaved(AdminScaffold(
      showMobileBottomNav: false,
      appBar: AppBar(
        title: const Text('Timetable Configuration'),
        actions: [
          IconButton(
            icon: const Icon(Icons.delete_sweep_outlined),
            tooltip: 'Clear All Slots',
            onPressed: () => _clearAllSlots(),
          ),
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
      ),
      body: SafeArea(
        top: false,
        bottom: true,
        child: FrozenWhileSaving(
        saving: _saving,
        child: configAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => ErrorView(
          error: e,
          onRetry: () => ref.invalidate(timetableConfigProvider),
        ),
        data: (config) {
          _initFromConfig(config);

          return RefreshIndicator(
            onRefresh: () async => ref.invalidate(timetableConfigProvider),
            child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const _GradesTaughtCard(),
                const SizedBox(height: 16),
                const SubjectsCard(),
                const SizedBox(height: 12),
                const _BoardCard(),
                const SizedBox(height: 16),

                // ── Periods per day ────────────────────────────────────
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: mindForgeCardDecoration(),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Basic Settings',
                          style: TextStyle(
                              fontWeight: FontWeight.bold, fontSize: 15)),
                      const SizedBox(height: 16),
                      Row(
                        children: [
                          const Expanded(
                              child: Text('Periods Per Day',
                                  style: TextStyle(fontSize: 14))),
                          Container(
                            decoration: BoxDecoration(
                              color: AppColors.primary.withValues(alpha: 0.1),
                              borderRadius: BorderRadius.circular(8),
                            ),
                            padding: const EdgeInsets.symmetric(
                                horizontal: 12, vertical: 4),
                            child: Text(
                              '$_periodsPerDay',
                              style:       TextStyle(
                                  fontWeight: FontWeight.bold,
                                  fontSize: 20,
                                  color: AppColors.primary),
                            ),
                          ),
                        ],
                      ),
                      Slider(
                        value: _periodsPerDay.toDouble(),
                        min: 2,
                        max: 12,
                        divisions: 10,
                        label: '$_periodsPerDay periods',
                        activeColor: AppColors.primary,
                        onChanged: (v) => setState(() {
                          _periodsPerDay = v.round();
                          _syncPeriodTimes();
                        }),
                      ),
                      const Divider(),
                      // Transparent Material so the switch's ink paints inside
                      // this card. Without it the tile's nearest Material is
                      // above the card's coloured DecoratedBox, which hides the
                      // splash — Flutter asserts on exactly this in debug.
                      Material(
                        type: MaterialType.transparency,
                        child: SquashSwitchListTile(
                          value: _enableWeekends,
                          title: const Text('Sunday Classes'),
                          subtitle: const Text(
                              'Let teachers plan periods on Sundays. '
                              'Saturday is always a school day.'),
                          contentPadding: EdgeInsets.zero,
                          onChanged: (v) => setState(() => _enableWeekends = v),
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 16),

                // ── Period times ───────────────────────────────────────
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: mindForgeCardDecoration(),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Expanded(
                            child: Text('Period Timings',
                                style: TextStyle(
                                    fontWeight: FontWeight.bold, fontSize: 15)),
                          ),
                          Text('$_periodsPerDay periods',
                              style: const TextStyle(
                                  fontSize: 12,
                                  color: AppColors.textSecondary)),
                        ],
                      ),
                      const SizedBox(height: 4),
                      const Text(
                        'Set start and end time for each period.',
                        style: TextStyle(
                            fontSize: 12, color: AppColors.textSecondary),
                      ),
                      const SizedBox(height: 16),
                      ...List.generate(_periodsPerDay, (i) {
                        final pt = _periodTimes[i];
                        return Container(
                          margin: const EdgeInsets.only(bottom: 10),
                          padding: const EdgeInsets.symmetric(
                              horizontal: 12, vertical: 10),
                          decoration: BoxDecoration(
                            color: AppColors.primary
                                .withValues(alpha: 0.04),
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(
                                color: AppColors.primary
                                    .withValues(alpha: 0.15)),
                          ),
                          child: Row(
                            children: [
                              // Period label
                              Container(
                                width: 32,
                                height: 32,
                                decoration: BoxDecoration(
                                  color: AppColors.primary,
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: Center(
                                  child: Text(
                                    '${i + 1}',
                                    style: const TextStyle(
                                        color: Colors.white,
                                        fontWeight: FontWeight.bold,
                                        fontSize: 13),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 12),

                              // Start time
                              Expanded(
                                child: _TimeButton(
                                  label: 'Start',
                                  time: pt.start,
                                  onTap: () => _pickTime(i, true),
                                ),
                              ),
                              const Padding(
                                padding: EdgeInsets.symmetric(horizontal: 6),
                                child: Text('→',
                                    style: TextStyle(
                                        fontSize: 16,
                                        color: AppColors.textSecondary)),
                              ),

                              // End time
                              Expanded(
                                child: _TimeButton(
                                  label: 'End',
                                  time: pt.end,
                                  onTap: () => _pickTime(i, false),
                                ),
                              ),
                            ],
                          ),
                        );
                      }),
                    ],
                  ),
                ),

                const SizedBox(height: 20),

                // ── Save ───────────────────────────────────────────────
                SizedBox(
                  height: 50,
                  child: ElevatedButton.icon(
                    icon: _saving
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(
                                strokeWidth: 2, color: Colors.white))
                        : const Icon(Icons.save),
                    label: Text(_saving ? 'Saving...' : 'Save Configuration'),
                    onPressed: _saving ? null : _save,
                  ),
                ),
                const SizedBox(height: 20),
              ],
            ),
          ),
          );
        },
      ),
      ),
      ),
    ));
  }
}

/// Which grades the school teaches (#5). Every grade picker in the app lists
/// only these. Saves on each tap; the server refuses to drop a grade that
/// still has students, and that reason is shown.
class _GradesTaughtCard extends ConsumerStatefulWidget {
  const _GradesTaughtCard();

  @override
  ConsumerState<_GradesTaughtCard> createState() => _GradesTaughtCardState();
}

class _GradesTaughtCardState extends ConsumerState<_GradesTaughtCard> {
  bool _saving = false;

  Future<void> _toggle(List<int> current, int grade) async {
    if (_saving) return;
    final next = current.contains(grade)
        ? (current.where((g) => g != grade).toList())
        : ([...current, grade]..sort());
    // Removing a grade deletes its timetable from today on (server side), and
    // these chips save on tap, so a slip must not cost a built timetable.
    if (current.contains(grade)) {
      final ok = await showConfirmDialog(
        context,
        title: 'Stop teaching Grade $grade?',
        message: 'Grade $grade will disappear from grade pickers and '
            'registration, and its timetable from today onwards will be '
            'deleted. Past periods, homework, tests and fees are kept.',
        confirmLabel: 'Remove Grade $grade',
      );
      if (!ok || !mounted) return;
    }
    setState(() => _saving = true);
    try {
      await ref.read(apiClientProvider).setSchoolGrades(next);
      ref.invalidate(currentSchoolProvider);
      await ref.read(currentSchoolProvider.future);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(apiErrorMessage(e)),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final offered = ref.watch(schoolGradesProvider);
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: mindForgeCardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Grades Taught',
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
          const SizedBox(height: 4),
          const Text(
            'Only these grades appear in grade pickers and registration.',
            style: TextStyle(fontSize: 12, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            children: [
              for (final g in AppConstants.grades)
                FilterChip(
                  label: Text('Grade $g'),
                  selected: offered.contains(g),
                  onSelected: _saving ? null : (_) => _toggle(offered, g),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

/// The exam board the AI writes this school's tests and slides for: ICSE,
/// CBSE, or a board the admin types (e.g. a state board).
class _BoardCard extends ConsumerStatefulWidget {
  const _BoardCard();

  @override
  ConsumerState<_BoardCard> createState() => _BoardCardState();
}

class _BoardCardState extends ConsumerState<_BoardCard> {
  final _customCtrl = TextEditingController();
  bool _saving = false;
  // 'ICSE' | 'CBSE' | 'Other'; null until the school has loaded.
  String? _choice;

  @override
  void dispose() {
    _customCtrl.dispose();
    super.dispose();
  }

  Future<void> _save(String board) async {
    if (_saving) return;
    setState(() => _saving = true);
    try {
      // The server tidies the name ("cbse" → CBSE, ’ → '): show and keep
      // what it saved, not what was typed.
      final saved = await ref.read(apiClientProvider).setSchoolBoard(board);
      ref.invalidate(currentSchoolProvider);
      await ref.read(currentSchoolProvider.future);
      if (mounted) {
        setState(() {
          _choice = (saved == 'ICSE' || saved == 'CBSE') ? saved : 'Other';
          if (_choice == 'Other') _customCtrl.text = saved;
        });
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Board set to $saved')));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(apiErrorMessage(e)),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final school = ref.watch(currentSchoolProvider).valueOrNull;
    final saved = (school?['board'] as String?) ?? 'ICSE';
    if (_choice == null && school != null) {
      _choice = (saved == 'ICSE' || saved == 'CBSE') ? saved : 'Other';
      if (_choice == 'Other') _customCtrl.text = saved;
    }
    final choice = _choice ?? 'ICSE';
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: mindForgeCardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Board',
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
          const SizedBox(height: 4),
          Text(
            'The AI writes tests and slides for this board. Now: $saved',
            style: const TextStyle(fontSize: 12, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            children: [
              for (final b in const ['ICSE', 'CBSE', 'Other'])
                ChoiceChip(
                  label: Text(b == 'Other' ? 'Other (type it)' : b),
                  selected: choice == b,
                  onSelected: _saving
                      ? null
                      : (_) {
                          setState(() => _choice = b);
                          if (b != 'Other' && b != saved) _save(b);
                        },
                ),
            ],
          ),
          if (choice == 'Other') ...[
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _customCtrl,
                    maxLength: 60,
                    onChanged: (_) => setState(() {}),
                    textCapitalization: TextCapitalization.words,
                    decoration: const InputDecoration(
                      labelText: 'Board name',
                      hintText: 'e.g. Maharashtra State Board, IB, IGCSE',
                      border: OutlineInputBorder(),
                      isDense: true,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                FilledButton(
                  onPressed: _saving || _customCtrl.text.trim().isEmpty
                      ? null
                      : () => _save(_customCtrl.text.trim()),
                  child: const Text('Save'),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _PeriodTime {
  final TimeOfDay start;
  final TimeOfDay end;
  const _PeriodTime({required this.start, required this.end});
}

class _TimeButton extends StatelessWidget {
  final String label;
  final TimeOfDay time;
  final VoidCallback onTap;

  const _TimeButton({
    required this.label,
    required this.time,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final formatted =
        '${time.hour.toString().padLeft(2, '0')}:${time.minute.toString().padLeft(2, '0')}';
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: AppColors.divider),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label,
                style: const TextStyle(
                    fontSize: 10, color: AppColors.textSecondary)),
            const SizedBox(height: 2),
            Row(
              children: [
                      Icon(Icons.access_time,
                    size: 13, color: AppColors.primary),
                const SizedBox(width: 4),
                Text(formatted,
                    style: const TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: 14,
                        color: AppColors.textPrimary)),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
