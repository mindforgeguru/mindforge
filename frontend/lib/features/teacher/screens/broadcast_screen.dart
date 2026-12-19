import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_fonts/google_fonts.dart';

import '../../../core/providers/school_grades_provider.dart';
import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/broadcast_card.dart';
import '../../../core/utils/broadcast_paging.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/load_more_button.dart';
import '../../auth/providers/auth_provider.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../providers/teacher_provider.dart';
import '../widgets/teacher_scaffold.dart';
import '../../../core/utils/api_error.dart';
import 'package:mindforge/core/utils/text_limit.dart';
import 'package:mindforge/core/utils/unsaved_guard.dart';

// ─── Responsive helpers ───────────────────────────────────────────────────────
double _s(BuildContext ctx, double base, {double min = 0, double max = double.infinity}) {
  final w = MediaQuery.of(ctx).size.width;
  final scaled = base * (w / 390.0);
  return scaled.clamp(min == 0 ? base * 0.75 : min, max == double.infinity ? base * 1.4 : max);
}

double _fs(BuildContext ctx, double base, {double min = 10, double max = 22}) =>
    _s(ctx, base, min: min, max: max);

// ─── Screen ───────────────────────────────────────────────────────────────────

class TeacherBroadcastScreen extends ConsumerWidget {
  const TeacherBroadcastScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final hPad = _s(context, 14, min: 10, max: 20);
    final bcAsync = ref.watch(teacherBroadcastsProvider);
    final pages = ref.watch(teacherBroadcastPagesProvider);
    final myUserId = ref.watch(authProvider).userId;

    return TeacherScaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: FittedBox(
          fit: BoxFit.scaleDown,
          child: Text(
            'Broadcasts',
            style: GoogleFonts.poppins(
              fontSize: _fs(context, 16, min: 14, max: 20),
              fontWeight: FontWeight.w700,
              color: Colors.white,
            ),
          ),
        ),
        backgroundColor: AppColors.primary,
      ),
      body: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // ── Send New Broadcast button ───────────────────────────────────
          Padding(
            padding: EdgeInsets.fromLTRB(
                hPad, _s(context, 14, min: 10, max: 20),
                hPad, _s(context, 8, min: 6, max: 12)),
            child: FilledButton.icon(
              onPressed: () => _showSendDialog(context, ref),
              icon: Icon(Icons.campaign_outlined,
                  size: _s(context, 18, min: 16, max: 22)),
              label: Text(
                'Send New Broadcast',
                style: GoogleFonts.poppins(
                  fontSize: _fs(context, 13, min: 11, max: 15),
                  fontWeight: FontWeight.w600,
                ),
              ),
              style: FilledButton.styleFrom(
                backgroundColor: AppColors.accent,
                minimumSize: const Size(double.infinity, 48),
              ),
            ),
          ),

          // ── Broadcast list ─────────────────────────────────────────────
          Expanded(
            child: bcAsync.when(
              // "Load more" re-runs the provider; keep the list on screen.
              skipLoadingOnReload: true,
              loading: () => const ShimmerList(showAvatar: false),
              error: (e, _) => ErrorView(
                error: e,
                onRetry: () => ref.invalidate(teacherBroadcastsProvider),
              ),
              data: (list) => list.isEmpty
                  ? _EmptyState()
                  : RefreshIndicator(
                      onRefresh: () async =>
                          ref.invalidate(teacherBroadcastsProvider),
                      child: ListView.separated(
                        padding: EdgeInsets.fromLTRB(
                          hPad, _s(context, 4, min: 2, max: 8),
                          hPad, _s(context, 24, min: 16, max: 32),
                        ),
                        itemCount: list.length +
                            (broadcastsMayHaveMore(list.length, pages) ? 1 : 0),
                        separatorBuilder: (_, __) =>
                            SizedBox(height: _s(context, 8, min: 6, max: 12)),
                        itemBuilder: (_, i) {
                          if (i == list.length) {
                            return LoadMoreButton(
                              loading: bcAsync.isLoading,
                              onPressed: () => ref
                                  .read(teacherBroadcastPagesProvider.notifier)
                                  .state = pages + 1,
                            );
                          }
                          final bc = list[i];
                          // Only the sender can delete it here; the admin
                          // can remove any from the admin app.
                          final mine = bc.senderId == myUserId;
                          return BroadcastCard(
                            bc: bc,
                            onDelete: mine
                                ? () => confirmDeleteBroadcast(
                                      context,
                                      bc,
                                      () async {
                                        await ref
                                            .read(apiClientProvider)
                                            .deleteTeacherBroadcast(bc.id);
                                        ref.invalidate(teacherBroadcastsProvider);
                                        ref.invalidate(
                                            teacherDashboardSummaryProvider);
                                      },
                                    )
                                : null,
                          );
                        },
                      ),
                    ),
            ),
          ),
        ],
      ),
    );
  }

  void _showSendDialog(BuildContext context, WidgetRef ref) {
    showDialog(
      context: context,
      useRootNavigator: false,
      builder: (_) => _SendBroadcastDialog(
        onSent: () => ref.invalidate(teacherBroadcastsProvider),
      ),
    );
  }
}

// ─── Send Broadcast Dialog ────────────────────────────────────────────────────

class _SendBroadcastDialog extends ConsumerStatefulWidget {
  final VoidCallback onSent;
  const _SendBroadcastDialog({required this.onSent});

  @override
  ConsumerState<_SendBroadcastDialog> createState() =>
      _SendBroadcastDialogState();
}

class _SendBroadcastDialogState extends ConsumerState<_SendBroadcastDialog>
    with UnsavedChangesGuard {
  @override
  bool get hasUnsavedChanges =>
      _title.trim().isNotEmpty || _message.trim().isNotEmpty;

  @override
  String get unsavedMessage => "Your broadcast hasn't been sent yet.";

  // Shown in the dialog: a snackbar lands on the page behind its scrim.
  String? _error;

  final _formKey = GlobalKey<FormState>();
  // Set by a submit that fails: from then on each field re-checks as it is
  // edited, so its error clears once fixed instead of staying until Send.
  bool _showErrors = false;
  String _title = '';
  String _message = '';
  String _targetType = 'all';
  int? _targetGrade;
  bool _loading = false;

  @override
  Widget build(BuildContext context) {
    final sw = MediaQuery.of(context).size.width;
    final dialogWidth = (sw * 0.9).clamp(280.0, 480.0);

    return guardUnsavedPopup(saving: _loading, child: AlertDialog(
      title: FittedBox(
        fit: BoxFit.scaleDown,
        alignment: Alignment.centerLeft,
        child: Text(
          'Send Broadcast',
          style: GoogleFonts.poppins(
            fontWeight: FontWeight.w700,
            fontSize: _fs(context, 16, min: 14, max: 18),
            color: AppColors.primary,
          ),
        ),
      ),
      contentPadding: EdgeInsets.fromLTRB(
          _s(context, 20, min: 14, max: 24), 12,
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
                TextFormField(
                  decoration: const InputDecoration(labelText: 'Title'),
                  inputFormatters: const [CodePointLimit(200)],
                  onChanged: (v) => _title = v,
                  validator: (v) =>
                      v == null || v.trim().isEmpty ? 'Required' : null,
                ),
                SizedBox(height: _s(context, 10, min: 8, max: 14)),
                TextFormField(
                  decoration: const InputDecoration(labelText: 'Message'),
                  maxLines: 4,
                  maxLength: 2000,
                  inputFormatters: const [CodePointLimit(2000)],
                  buildCounter: codePointCounter(() => _message, 2000),
                  onChanged: (v) => _message = v,
                  validator: (v) =>
                      v == null || v.trim().isEmpty ? 'Required' : null,
                ),
                SizedBox(height: _s(context, 10, min: 8, max: 14)),
                Wrap(
                  spacing: _s(context, 8, min: 6, max: 12),
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      'Send to:',
                      style: GoogleFonts.poppins(
                        fontSize: _fs(context, 13, min: 11, max: 15),
                        color: AppColors.textSecondary,
                      ),
                    ),
                    ChoiceChip(
                      label: Text('Everyone',
                          style: GoogleFonts.poppins(
                              fontSize:
                                  _fs(context, 12, min: 10, max: 14))),
                      selected: _targetType == 'all',
                      onSelected: (_) =>
                          setState(() => _targetType = 'all'),
                      materialTapTargetSize: MaterialTapTargetSize.padded,
                    ),
                    ChoiceChip(
                      label: Text('Specific Grade',
                          style: GoogleFonts.poppins(
                              fontSize:
                                  _fs(context, 12, min: 10, max: 14))),
                      selected: _targetType == 'grade',
                      onSelected: (_) =>
                          setState(() => _targetType = 'grade'),
                      materialTapTargetSize: MaterialTapTargetSize.padded,
                    ),
                  ],
                ),
                if (_targetType == 'grade') ...[
                  SizedBox(height: _s(context, 10, min: 8, max: 14)),
                  DropdownButtonFormField<int>(
                    initialValue: _targetGrade,
                    decoration:
                        const InputDecoration(labelText: 'Select Grade'),
                    isExpanded: true,
                    items: pickableGrades(ref.watch(schoolGradesProvider), keep: _targetGrade)
                        .map((g) => DropdownMenuItem(
                              value: g,
                              child: Text('Grade $g'),
                            ))
                        .toList(),
                    onChanged: (v) => setState(() => _targetGrade = v),
                    validator: (v) =>
                        v == null ? 'Please select a grade' : null,
                  ),
                ],
                if (_error != null) ...[
                  const SizedBox(height: 8),
                  Text(_error!,
                      style: GoogleFonts.poppins(
                          fontSize: _fs(context, 12, min: 11, max: 14),
                          color: AppColors.error)),
                ],
                SizedBox(height: _s(context, 4, min: 2, max: 8)),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _loading ? null : () => Navigator.pop(context),
          child: Text('Cancel',
              style: GoogleFonts.poppins(
                  fontSize: _fs(context, 13, min: 11, max: 15))),
        ),
        FilledButton(
          onPressed: _loading ? null : _submit,
          style: FilledButton.styleFrom(
              backgroundColor: AppColors.accent,
              minimumSize: const Size(80, 44)),
          child: _loading
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(
                      strokeWidth: 2, color: Colors.white))
              : Text('Send',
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
      await api.sendBroadcast({
        'title': _title,
        'message': _message,
        'target_type': _targetType,
        if (_targetType == 'grade') 'target_grade': _targetGrade,
      });
      widget.onSent();
      if (mounted) {
        Navigator.pop(context);
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Broadcast sent!')),
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() => _error = apiErrorMessage(e));
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }
}

// ─── Empty State ──────────────────────────────────────────────────────────────

class _EmptyState extends StatelessWidget {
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
              Icon(Icons.campaign_outlined,
                  size: iconSize,
                  color: AppColors.textMuted.withValues(alpha: 0.4)),
              SizedBox(height: _s(context, 14, min: 10, max: 20)),
              Text(
                'No broadcasts yet',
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
