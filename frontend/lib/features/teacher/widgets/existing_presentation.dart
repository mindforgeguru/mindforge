import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/widgets/hold_to_confirm_button.dart';
import '../providers/presentation_provider.dart';

/// What to do about the presentation a chapter already has.
enum DeckChoice { useOld, createNew }

/// "32 slides · made by asha on 12 Dec 2026"
String deckSummary(Map<String, dynamic> deck) {
  final made = DateTime.tryParse(deck['created_at']?.toString() ?? '')?.toLocal();
  final slides = (deck['total_slides'] as num?)?.toInt() ?? 0;
  return '$slides slide${slides == 1 ? '' : 's'} · made by '
      '${deck['created_by_username']}'
      '${made == null ? '' : ' on ${DateFormat('d MMM yyyy').format(made)}'}';
}

/// Presentations are kept for the school and reused every year, so before a
/// new one is made the teacher sees the old one. Null when they cancel.
/// Creating takes a hold: it replaces the old one for everybody, for good.
Future<DeckChoice?> askOldOrNew(
        BuildContext context, Map<String, dynamic> existing) =>
    showDialog<DeckChoice>(
      context: context,
      builder: (ctx) {
        final teaching = (existing['teaching_count'] as num?)?.toInt() ?? 0;
        return AlertDialog(
          title: Text('"${existing['chapter_name']}" already has a presentation'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(deckSummary(existing)),
                const SizedBox(height: 10),
                const Text(
                    'You can use it again for your class. A new one replaces '
                    'it for every teacher, and the old one is lost.'),
                if (teaching > 0) ...[
                  const SizedBox(height: 10),
                  Text(
                    teaching == 1
                        ? '1 teacher is part-way through it and would start '
                            'again from the first slide.'
                        : '$teaching teachers are part-way through it and '
                            'would start again from the first slide.',
                    style: const TextStyle(
                        color: AppColors.error, fontWeight: FontWeight.w600),
                  ),
                ],
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: () => Navigator.pop(ctx, DeckChoice.useOld),
                    child: const Text('Use this one'),
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            HoldToConfirmButton(
              label: 'Create new',
              onConfirmed: () => Navigator.pop(ctx, DeckChoice.createNew),
            ),
          ],
        );
      },
    );

/// Puts a presentation on the teacher's dashboard and opens it.
Future<void> adoptAndOpen(BuildContext context, WidgetRef ref, int id) async {
  await ref.read(apiClientProvider).adoptPresentation(id);
  ref.invalidate(presentationLibraryProvider);
  ref.invalidate(presentationListProvider);
  ref.invalidate(presentationDetailProvider(id));
  if (!context.mounted) return;
  context.go('${RouteNames.teacherDashboard}/presentations/$id');
}
