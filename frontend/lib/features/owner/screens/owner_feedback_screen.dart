import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:intl/intl.dart';

import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/api_error.dart';

/// Every school's "Report a problem" submissions. These used to reach only the
/// reporter's school admin, who can't fix a bug in the app.
class OwnerFeedbackScreen extends ConsumerStatefulWidget {
  const OwnerFeedbackScreen({super.key});

  @override
  ConsumerState<OwnerFeedbackScreen> createState() =>
      _OwnerFeedbackScreenState();
}

class _OwnerFeedbackScreenState extends ConsumerState<OwnerFeedbackScreen> {
  bool _onlyOpen = false;
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _reports = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await ref
          .read(apiClientProvider)
          .getOwnerFeedback(onlyOpen: _onlyOpen);
      if (!mounted) return;
      setState(() {
        _reports = list;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = apiErrorMessage(e);
        _loading = false;
      });
    }
  }

  Future<void> _resolve(int id) async {
    try {
      await ref.read(apiClientProvider).resolveOwnerFeedback(id);
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Could not mark resolved: ${apiErrorMessage(e)}'),
        backgroundColor: AppColors.error,
      ));
    }
  }

  String _when(String? iso) {
    final dt = iso == null ? null : DateTime.tryParse(iso)?.toLocal();
    return dt == null ? '' : DateFormat('dd MMM yyyy, hh:mm a').format(dt);
  }

  @override
  Widget build(BuildContext context) {
    final open = _reports.where((r) => r['resolved'] != true).length;
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        backgroundColor: AppColors.primary,
        foregroundColor: Colors.white,
        title: Text('Problem reports',
            style: GoogleFonts.poppins(fontWeight: FontWeight.w700, fontSize: 16)),
        actions: [
          PopupMenuButton<bool>(
            tooltip: 'Filter',
            initialValue: _onlyOpen,
            icon: const Icon(Icons.filter_list),
            onSelected: (v) {
              setState(() => _onlyOpen = v);
              _load();
            },
            itemBuilder: (_) => const [
              PopupMenuItem(value: false, child: Text('All reports')),
              PopupMenuItem(value: true, child: Text('Open only')),
            ],
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _body(open),
      ),
    );
  }

  Widget _body(int open) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) {
      return ListView(physics: const AlwaysScrollableScrollPhysics(), children: [
        const SizedBox(height: 120),
        Center(child: Text(_error!, textAlign: TextAlign.center)),
      ]);
    }
    if (_reports.isEmpty) {
      return ListView(physics: const AlwaysScrollableScrollPhysics(), children: [
        const SizedBox(height: 120),
        Center(
          child: Text(_onlyOpen ? 'No open reports.' : 'No reports yet.',
              style: GoogleFonts.poppins(color: AppColors.textMuted)),
        ),
      ]);
    }
    return ListView.separated(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
      itemCount: _reports.length + 1,
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      itemBuilder: (_, i) {
        if (i == 0) {
          return Text('$open open · ${_reports.length} shown',
              style: GoogleFonts.poppins(
                  fontSize: 12, color: AppColors.textMuted));
        }
        final r = _reports[i - 1];
        final resolved = r['resolved'] == true;
        final who = [r['username'], r['role']]
            .whereType<String>()
            .where((s) => s.isNotEmpty)
            .join(' · ');
        return Opacity(
          opacity: resolved ? 0.55 : 1,
          child: Container(
            padding: const EdgeInsets.all(14),
            decoration: mindForgeCardDecoration(),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(children: [
                  Expanded(
                    child: Text(r['school_name'] as String? ?? 'No school',
                        style: GoogleFonts.poppins(
                            fontWeight: FontWeight.w700,
                            color: AppColors.primary)),
                  ),
                  if (resolved)
                    Text('Resolved',
                        style: GoogleFonts.poppins(
                            fontSize: 12, color: AppColors.success)),
                ]),
                const SizedBox(height: 2),
                Text(
                  [who, if ((r['route'] as String?)?.isNotEmpty ?? false) r['route'],
                    // Which build to look at; only the school's admin saw it.
                    if ((r['app_version'] as String?)?.isNotEmpty ?? false)
                      'v${r['app_version']}',
                    _when(r['created_at'] as String?)]
                      .where((s) => s.toString().isNotEmpty)
                      .join('  ·  '),
                  style: GoogleFonts.poppins(
                      fontSize: 11, color: AppColors.textMuted),
                ),
                const SizedBox(height: 8),
                SelectableText(r['message'] as String? ?? '',
                    style: GoogleFonts.poppins(fontSize: 13, height: 1.4)),
                if (!resolved)
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton.icon(
                      onPressed: () => _resolve(r['id'] as int),
                      icon: const Icon(Icons.check_circle_outline, size: 18),
                      label: const Text('Mark resolved'),
                      style: TextButton.styleFrom(
                          foregroundColor: AppColors.success,
                          minimumSize: const Size(44, 44)),
                    ),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}
