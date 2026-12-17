import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:intl/intl.dart';

import '../models/homework.dart';
import '../theme/app_theme.dart';
import '../utils/api_error.dart';
import 'package:mindforge/core/widgets/link_text.dart';

double _s(BuildContext ctx, double base, {double min = 0, double max = double.infinity}) {
  final w = MediaQuery.of(ctx).size.width;
  final scaled = base * (w / 390.0);
  return scaled.clamp(min == 0 ? base * 0.75 : min, max == double.infinity ? base * 1.4 : max);
}

double _fs(BuildContext ctx, double base, {double min = 10, double max = 22}) =>
    _s(ctx, base, min: min, max: max);

/// Asks, names the broadcast, then runs [delete]. Reports failure (e.g. 403,
/// or it was already deleted) in a snackbar.
Future<void> confirmDeleteBroadcast(
  BuildContext context,
  BroadcastModel bc,
  Future<void> Function() delete,
) async {
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: const Text('Delete broadcast?'),
      content: Text(
        '"${bc.title}" will be removed for everyone it was sent to. '
        "Notifications already delivered to phones can't be recalled.",
      ),
      actions: [
        TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel')),
        FilledButton(
          style: FilledButton.styleFrom(backgroundColor: AppColors.error),
          onPressed: () => Navigator.pop(ctx, true),
          child: const Text('Delete'),
        ),
      ],
    ),
  );
  if (ok != true || !context.mounted) return;
  final messenger = ScaffoldMessenger.of(context);
  try {
    await delete();
    messenger.showSnackBar(const SnackBar(
      content: Text('Broadcast deleted.'),
      backgroundColor: AppColors.success,
    ));
  } catch (e) {
    messenger.showSnackBar(SnackBar(
      content: Text('Could not delete: ${apiErrorMessage(e)}'),
      backgroundColor: AppColors.error,
    ));
  }
}

// ─── Broadcast card (teacher and admin lists) ───────────────────────────────────────────────────────────

class BroadcastCard extends StatelessWidget {
  final BroadcastModel bc;

  /// Shows a delete button when set.
  final VoidCallback? onDelete;
  const BroadcastCard({super.key, required this.bc, this.onDelete});

  @override
  Widget build(BuildContext context) {
    final pad = _s(context, 14, min: 10, max: 20);
    final targetLabel = bc.targetType == 'grade' && bc.targetGrade != null
        ? 'Grade ${bc.targetGrade}'
        : 'Everyone';

    return Container(
      padding: EdgeInsets.all(pad),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        boxShadow: const [
          BoxShadow(
              color: Color(0x0C1D3557), blurRadius: 10, offset: Offset(0, 3)),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: EdgeInsets.symmetric(
                  horizontal: _s(context, 8, min: 6, max: 12),
                  vertical: _s(context, 3, min: 2, max: 5),
                ),
                decoration: BoxDecoration(
                  color: AppColors.accent.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  targetLabel,
                  style: GoogleFonts.poppins(
                    fontSize: _fs(context, 10, min: 9, max: 12),
                    fontWeight: FontWeight.w600,
                    color: AppColors.accentText,
                  ),
                ),
              ),
              const Spacer(),
              Text(
                DateFormat('dd MMM yyyy').format(bc.createdAt),
                style: GoogleFonts.poppins(
                  fontSize: _fs(context, 11, min: 10, max: 13),
                  color: AppColors.textMuted,
                ),
              ),
            ],
          ),
          SizedBox(height: _s(context, 6, min: 4, max: 10)),
          Text(
            bc.title,
            style: GoogleFonts.poppins(
              fontSize: _fs(context, 14, min: 12, max: 17),
              fontWeight: FontWeight.w700,
              color: AppColors.primary,
            ),
          ),
          SizedBox(height: _s(context, 4, min: 3, max: 6)),
          LinkText(
            bc.message,
            style: GoogleFonts.poppins(
              fontSize: _fs(context, 12, min: 11, max: 14),
              color: AppColors.textSecondary,
              height: 1.4,
            ),
          ),
          SizedBox(height: _s(context, 6, min: 4, max: 10)),
          Row(
            children: [
              Icon(Icons.person_outline,
                  size: _s(context, 13, min: 11, max: 15),
                  color: AppColors.textMuted),
              SizedBox(width: _s(context, 4, min: 3, max: 6)),
              Expanded(
                child: Text(
                  'Sent by ${bc.senderUsername}',
                  style: GoogleFonts.poppins(
                    fontSize: _fs(context, 11, min: 10, max: 13),
                    color: AppColors.textMuted,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              if (onDelete != null)
                IconButton(
                  onPressed: onDelete,
                  tooltip: 'Delete broadcast',
                  icon: const Icon(Icons.delete_outline_rounded,
                      color: AppColors.error),
                  visualDensity: VisualDensity.compact,
                  constraints:
                      const BoxConstraints(minWidth: 44, minHeight: 44),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

