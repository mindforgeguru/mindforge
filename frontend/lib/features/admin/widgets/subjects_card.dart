import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/api/api_client.dart';
import '../../../core/utils/api_error.dart';
import '../../../core/providers/school_grades_provider.dart';
import '../../../core/providers/school_logo_provider.dart';
import '../../../core/providers/school_subjects_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/confirm_dialog.dart';

/// The school's subjects, each once, with the grades that study it. Teachers
/// can only pick from this list. Each change saves at once; the server refuses
/// a second copy of a subject and says why.
class SubjectsCard extends ConsumerStatefulWidget {
  const SubjectsCard({super.key});

  @override
  ConsumerState<SubjectsCard> createState() => _SubjectsCardState();
}

class _SubjectsCardState extends ConsumerState<SubjectsCard> {
  bool _saving = false;

  /// Saves [next] in place of [current]. Returns the problem, or null.
  Future<String?> _save(List<SchoolSubject> current, List<SchoolSubject> next) async {
    setState(() => _saving = true);
    try {
      await ref.read(apiClientProvider).setSchoolSubjects(next, expected: current);
      return null;
    } catch (e) {
      return apiErrorMessage(e);
    } finally {
      // Also after a refusal: another admin may have changed the list.
      ref.invalidate(currentSchoolProvider);
      try {
        await ref.read(currentSchoolProvider.future);
      } catch (_) {
        // The list on screen stays; the next save is checked against it.
      }
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _edit([SchoolSubject? subject]) async {
    await showDialog<void>(
      context: context,
      builder: (_) => _SubjectDialog(
        subject: subject,
        offered: ref.read(schoolGradesProvider),
        onSave: (saved) {
          final current = ref.read(schoolSubjectsProvider);
          return _save(current, [
            for (final s in current) s.name == subject?.name ? saved : s,
            if (subject == null) saved,
          ]);
        },
      ),
    );
  }

  Future<void> _remove(SchoolSubject subject) async {
    final ok = await showConfirmDialog(
      context,
      title: 'Remove ${subject.name}?',
      message: 'Teachers will no longer be able to choose ${subject.name}. '
          'Homework, tests, marks and timetables already saved in it are kept.',
      confirmLabel: 'Remove',
    );
    if (!ok || !mounted) return;
    final current = ref.read(schoolSubjectsProvider);
    final problem = await _save(
        current, [for (final s in current) if (s.name != subject.name) s]);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(problem ?? '${subject.name} removed'),
      backgroundColor: problem == null ? null : AppColors.error,
    ));
  }

  String _gradesText(SchoolSubject s, List<int> offered) {
    final grades = [for (final g in offered) if (s.grades.contains(g)) g];
    if (grades.length == offered.length) return 'All grades';
    if (grades.isEmpty) return 'No grade';
    return '${grades.length == 1 ? 'Grade' : 'Grades'} ${grades.join(', ')}';
  }

  @override
  Widget build(BuildContext context) {
    final loaded = ref.watch(currentSchoolProvider).valueOrNull != null;
    final subjects = ref.watch(schoolSubjectsProvider);
    final offered = ref.watch(schoolGradesProvider);
    final busy = _saving || !loaded;
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: mindForgeCardDecoration(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Subjects',
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
          const SizedBox(height: 4),
          const Text(
            'Teachers can only choose from this list. '
            'Tap a subject to change its grades.',
            style: TextStyle(fontSize: 12, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 8),
          for (final s in subjects)
            Row(
              children: [
                Expanded(
                  child: Material(
                    color: Colors.transparent,
                    child: InkWell(
                      borderRadius: BorderRadius.circular(8),
                      onTap: busy ? null : () => _edit(s),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 8),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(s.name,
                                style: const TextStyle(
                                    fontWeight: FontWeight.w600, fontSize: 14)),
                            Text(_gradesText(s, offered),
                                style: const TextStyle(
                                    fontSize: 12,
                                    color: AppColors.textSecondary)),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
                IconButton(
                  tooltip: 'Remove ${s.name}',
                  icon: const Icon(Icons.delete_outline, size: 20),
                  color: AppColors.textSecondary,
                  onPressed: busy ? null : () => _remove(s),
                ),
              ],
            ),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: busy ? null : () => _edit(),
              icon: const Icon(Icons.add, size: 18),
              label: const Text('Add subject'),
            ),
          ),
        ],
      ),
    );
  }
}

/// Adds a subject, or changes an existing one's grades. The name of an
/// existing subject is fixed: saved homework, tests and marks carry it.
class _SubjectDialog extends StatefulWidget {
  final SchoolSubject? subject;
  final List<int> offered;
  final Future<String?> Function(SchoolSubject) onSave;
  const _SubjectDialog(
      {required this.subject, required this.offered, required this.onSave});

  @override
  State<_SubjectDialog> createState() => _SubjectDialogState();
}

class _SubjectDialogState extends State<_SubjectDialog> {
  final _name = TextEditingController();
  late final Set<int> _grades = {...(widget.subject?.grades ?? widget.offered)};
  bool _saving = false;
  String? _problem;

  bool get _isNew => widget.subject == null;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_saving) return;
    setState(() {
      _saving = true;
      _problem = null;
    });
    final problem = await widget.onSave(SchoolSubject(
        _isNew ? _name.text.trim() : widget.subject!.name,
        _grades.toList()..sort()));
    if (!mounted) return;
    if (problem == null) {
      Navigator.pop(context);
    } else {
      setState(() {
        _saving = false;
        _problem = problem;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final ready = !_saving &&
        widget.offered.any(_grades.contains) &&
        (!_isNew || _name.text.trim().isNotEmpty);
    return AlertDialog(
      title: Text(_isNew ? 'Add subject' : widget.subject!.name),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (_isNew) ...[
              TextField(
                controller: _name,
                autofocus: true,
                maxLength: 60,
                enabled: !_saving,
                textCapitalization: TextCapitalization.words,
                onChanged: (_) => setState(() => _problem = null),
                decoration: const InputDecoration(
                    labelText: 'Subject name',
                    hintText: 'e.g. Hindi, Sanskrit, French'),
              ),
              const SizedBox(height: 8),
            ],
            const Text('Grades that study it',
                style: TextStyle(fontSize: 12, color: AppColors.textSecondary)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              children: [
                for (final g in widget.offered)
                  FilterChip(
                    label: Text('Grade $g'),
                    selected: _grades.contains(g),
                    onSelected: _saving
                        ? null
                        : (on) => setState(() {
                              on ? _grades.add(g) : _grades.remove(g);
                              _problem = null;
                            }),
                  ),
              ],
            ),
            if (_problem != null) ...[
              const SizedBox(height: 12),
              Text(_problem!,
                  style: const TextStyle(color: AppColors.error, fontSize: 13)),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: ready ? _submit : null,
          child: Text(_saving ? 'Saving…' : (_isNew ? 'Add' : 'Save')),
        ),
      ],
    );
  }
}
