import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../api/api_client.dart';
import '../utils/constants.dart';
import 'package:mindforge/core/utils/text_limit.dart';
import 'package:mindforge/core/utils/unsaved_guard.dart';

/// Show a "Report a problem" modal. Submits the message + the user's current
/// route to /api/feedback so the admin can see where the user was.
Future<void> showReportProblemDialog(BuildContext context, WidgetRef ref) async {
  // Read the route here, from the screen's context. The dialog itself is
  // pushed on the root navigator, above every GoRoute, so the same lookup
  // from inside it throws — which used to surface as "Could not send" on
  // every report. The route is context for the admin, never a reason to
  // refuse a report, so a failed lookup just sends without it.
  String? route;
  try {
    route = GoRouterState.of(context).uri.path;
  } catch (_) {
    route = null;
  }
  final messenger = ScaffoldMessenger.maybeOf(context);
  await showDialog<void>(
    context: context,
    builder: (ctx) => _ReportProblemDialog(route: route, messenger: messenger),
  );
}

class _ReportProblemDialog extends ConsumerStatefulWidget {
  final String? route;
  final ScaffoldMessengerState? messenger;
  const _ReportProblemDialog({this.route, this.messenger});

  @override
  ConsumerState<_ReportProblemDialog> createState() => _ReportProblemDialogState();
}

class _ReportProblemDialogState extends ConsumerState<_ReportProblemDialog>
    with UnsavedChangesGuard {
  @override
  bool get hasUnsavedChanges => _controller.text.trim().isNotEmpty;

  @override
  String get unsavedMessage => "Your report hasn't been sent yet.";

  final _controller = TextEditingController();
  bool _submitting = false;
  String? _error;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_submitting) return;
    final msg = _controller.text.trim();
    if (msg.length < 3) {
      setState(() => _error = 'Please write at least 3 characters.');
      return;
    }
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      final api = ref.read(apiClientProvider);
      // The version tells the admin which build the report came from; their
      // Feedback list shows it, but no report ever carried one.
      await api.submitFeedback(
          message: msg,
          appVersion: AppConstants.appVersion,
          route: widget.route);
      if (!mounted) return;
      Navigator.of(context).pop();
      widget.messenger?.showSnackBar(
        const SnackBar(content: Text('Thanks — your report was sent.')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _submitting = false;
        _error = 'Could not send. Please try again.';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return guardUnsavedPopup(saving: _submitting, child: AlertDialog(
      title: const Text('Report a problem'),
      // Scrollable: with the keyboard up on a short phone (iPhone SE) the
      // two-line validation message overflowed the dialog by 11 px.
      content: SingleChildScrollView(child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextField(
            controller: _controller,
            maxLines: 5,
            maxLength: 4000,
            inputFormatters: const [CodePointLimit(4000)],
            buildCounter: codePointCounter(() => _controller.text, 4000),
            autofocus: true,
            enabled: !_submitting,
            decoration: const InputDecoration(
              hintText: 'What went wrong? What were you trying to do?',
              border: OutlineInputBorder(),
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text(_error!, style: const TextStyle(color: Colors.red)),
          ],
        ],
      )),
      actions: [
        TextButton(
          onPressed: _submitting ? null : () => Navigator.of(context).pop(),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: _submitting ? null : _submit,
          child: _submitting
              ? const SizedBox(
                  width: 16, height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Text('Send'),
        ),
      ],
    ));
  }
}
