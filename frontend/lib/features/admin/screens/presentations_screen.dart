import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/api/api_client.dart';
import '../../../core/providers/school_grades_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/api_error.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/hold_to_confirm_button.dart';
import '../../teacher/providers/presentation_provider.dart';
import '../../teacher/widgets/existing_presentation.dart';
import '../widgets/admin_scaffold.dart';

/// Every presentation the school keeps. They stay from year to year, whoever
/// made them, and only the admin can delete one.
class AdminPresentationsScreen extends ConsumerStatefulWidget {
  const AdminPresentationsScreen({super.key});

  @override
  ConsumerState<AdminPresentationsScreen> createState() =>
      _AdminPresentationsScreenState();
}

class _AdminPresentationsScreenState
    extends ConsumerState<AdminPresentationsScreen> {
  int? _grade;
  int? _deleting;

  Future<void> _delete(Map<String, dynamic> deck) async {
    final teaching = ((deck['adopter_count'] as num?)?.toInt() ?? 0) -
        ((deck['completed_count'] as num?)?.toInt() ?? 0);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete presentation?'),
        content: Text(
            '"${deck['chapter_name']}" (Grade ${deck['grade']} '
            '${deck['subject']}) will be deleted for every teacher, for good. '
            'To teach it again, a teacher has to create a new one.'
            '${teaching > 0 ? '\n\n$teaching teacher${teaching == 1 ? ' is' : 's are'} '
                'teaching from it now.' : ''}'),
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
    if (ok != true || !mounted) return;
    final id = deck['presentation_id'] as int;
    setState(() => _deleting = id);
    String message;
    try {
      await ref.read(apiClientProvider).deletePresentation(id);
      message = 'Deleted "${deck['chapter_name']}".';
    } catch (e) {
      message = apiErrorMessage(e);
    }
    if (!mounted) return;
    setState(() => _deleting = null);
    ref.invalidate(presentationLibraryProvider);
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  @override
  Widget build(BuildContext context) {
    final decks = ref.watch(presentationLibraryProvider);
    return AdminScaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(title: const Text('Presentations')),
      body: RefreshIndicator(
        onRefresh: () async => ref.invalidate(presentationLibraryProvider),
        child: decks.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => ErrorView(
            error: e,
            onRetry: () => ref.invalidate(presentationLibraryProvider),
          ),
          data: (all) {
            final shown = [
              for (final d in all)
                if (_grade == null || d['grade'] == _grade) d
            ];
            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const Text(
                  'Presentations are kept from year to year, even after the '
                  'teacher who made one leaves. Only you can delete them.',
                  style: TextStyle(color: AppColors.textSecondary),
                ),
                const SizedBox(height: 12),
                Wrap(spacing: 8, children: [
                  for (final g in <int?>[null, ...ref.watch(schoolGradesProvider)])
                    ChoiceChip(
                      label: Text(g == null ? 'All' : 'Grade $g'),
                      selected: _grade == g,
                      onSelected: (_) => setState(() => _grade = g),
                    ),
                ]),
                const SizedBox(height: 12),
                if (shown.isEmpty)
                  const Padding(
                    padding: EdgeInsets.only(top: 60),
                    child: Center(
                      child: Text('No presentations yet.',
                          style: TextStyle(color: AppColors.textMuted)),
                    ),
                  ),
                for (final d in shown)
                  Card(
                    color: AppColors.cardBackground,
                    child: ListTile(
                      title: Text('${d['chapter_name']}',
                          style: const TextStyle(
                              fontWeight: FontWeight.w600,
                              color: AppColors.textPrimary)),
                      subtitle: Text(
                          'Grade ${d['grade']} · ${d['subject']}\n'
                          '${switch (d['status']) {
                        'PROCESSING' => 'Being made now',
                        'FAILED' => 'Could not be made',
                        _ => deckSummary(d),
                      }}'),
                      isThreeLine: true,
                      trailing: IconButton(
                        tooltip: 'Delete ${d['chapter_name']}',
                        icon: _deleting == d['presentation_id']
                            ? const SizedBox(
                                width: 18, height: 18,
                                child: CircularProgressIndicator(strokeWidth: 2))
                            : const Icon(Icons.delete_outline,
                                color: AppColors.error),
                        onPressed:
                            _deleting == null ? () => _delete(d) : null,
                      ),
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}
