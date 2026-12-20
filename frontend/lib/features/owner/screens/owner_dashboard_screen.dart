import '../../../core/utils/api_error.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_fonts/google_fonts.dart';

import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/confirm_dialog.dart';
import '../../../core/utils/logout_confirm.dart';
import '../../auth/providers/auth_provider.dart';
import '../../auth/screens/mfa_setup_screen.dart';
import 'owner_feedback_screen.dart';
import 'package:mindforge/core/utils/text_limit.dart';

/// Platform-owner console: create/list schools and provision their admins.
class OwnerDashboardScreen extends ConsumerStatefulWidget {
  const OwnerDashboardScreen({super.key});

  @override
  ConsumerState<OwnerDashboardScreen> createState() =>
      _OwnerDashboardScreenState();
}

class _OwnerDashboardScreenState extends ConsumerState<OwnerDashboardScreen> {
  List<Map<String, dynamic>> _schools = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      // Keep the list up while refreshing: the spinner replaced it and lost
      // the owner's place after every action.
      _loading = _schools.isEmpty;
      _error = null;
    });
    try {
      final schools = await ref.read(apiClientProvider).getOwnerSchools();
      if (!mounted) return;
      setState(() {
        _schools = schools;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = 'Could not load schools: ${apiErrorMessage(e)}';
        _loading = false;
      });
    }
  }

  void _snack(String msg, {bool error = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(msg),
      backgroundColor: error ? AppColors.error : AppColors.success,
      behavior: SnackBarBehavior.floating,
    ));
  }

  @override
  Widget build(BuildContext context) {
    final username = ref.watch(authProvider).username ?? 'Owner';
    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        backgroundColor: AppColors.primary,
        foregroundColor: Colors.white,
        // Short enough to fit beside four action icons on a 375 pt phone.
        title: Text('Owner Console',
            style: GoogleFonts.poppins(
                fontWeight: FontWeight.w700, fontSize: 16)),
        actions: [
          IconButton(
            tooltip: 'Problem reports',
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const OwnerFeedbackScreen()),
            ),
            icon: const Icon(Icons.feedback_outlined),
          ),
          IconButton(
            tooltip: 'Refresh',
            onPressed: _load,
            icon: const Icon(Icons.refresh),
          ),
          IconButton(
            // The owner reaches every school on the platform, so this is the
            // single account where a second factor is worth the most.
            tooltip: 'Two-factor authentication',
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(builder: (_) => const MfaSetupScreen()),
            ),
            icon: const Icon(Icons.verified_user_outlined),
          ),
          IconButton(
            tooltip: 'Log out',
            onPressed: () => confirmLogout(context, ref),
            icon: const Icon(Icons.logout),
          ),
          const SizedBox(width: 8),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: AppColors.primary,
        foregroundColor: Colors.white,
        onPressed: () => _showSchoolForm(),
        icon: const Icon(Icons.add),
        label: Text('Add School', style: GoogleFonts.poppins(fontWeight: FontWeight.w600)),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _buildBody(username),
      ),
    );
  }

  Widget _buildBody(String username) {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null) {
      return ListView(children: [
        const SizedBox(height: 120),
        Center(child: Text(_error!, style: GoogleFonts.poppins(color: AppColors.error))),
      ]);
    }
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
      children: [
        Text('Welcome, $username',
            style: GoogleFonts.poppins(
                fontSize: 20, fontWeight: FontWeight.w800, color: AppColors.textPrimary)),
        const SizedBox(height: 2),
        Text('${_schools.length} school${_schools.length == 1 ? '' : 's'} on the platform',
            style: GoogleFonts.poppins(fontSize: 13, color: AppColors.textSecondary)),
        const SizedBox(height: 16),
        if (_schools.isEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 40),
            child: Center(
              child: Text('No schools yet. Tap "Add School" to onboard one.',
                  style: GoogleFonts.poppins(color: AppColors.textSecondary)),
            ),
          ),
        for (final s in _schools) _schoolCard(s),
      ],
    );
  }

  Widget _schoolCard(Map<String, dynamic> s) {
    final active = s['is_active'] == true;
    final contact = [s['contact_email'], s['contact_phone']]
        .whereType<String>()
        .where((v) => v.isNotEmpty)
        .join(' · ');
    final counts = [
      ('Admins', s['admin_count']),
      ('Teachers', s['teacher_count']),
      ('Students', s['student_count']),
      ('Parents', s['parent_count']),
    ];
    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.divider),
      ),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(s['name'] ?? '—',
                        style: GoogleFonts.poppins(
                            fontSize: 16, fontWeight: FontWeight.w700,
                            color: AppColors.textPrimary)),
                    Text(s['slug'] ?? '',
                        style: GoogleFonts.poppins(
                            fontSize: 12, color: AppColors.textSecondary)),
                    if (contact.isNotEmpty)
                      Text(contact,
                          style: GoogleFonts.poppins(
                              fontSize: 12, color: AppColors.textSecondary)),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Edit school',
                onPressed: () => _showSchoolForm(s),
                icon: const Icon(Icons.edit_outlined, size: 18),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: (active ? AppColors.success : AppColors.error)
                      .withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(active ? 'Active' : 'Suspended',
                    style: GoogleFonts.poppins(
                        fontSize: 11, fontWeight: FontWeight.w600,
                        color: active ? AppColors.success : AppColors.error)),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final c in counts)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  decoration: BoxDecoration(
                    color: AppColors.background,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppColors.divider),
                  ),
                  child: Text('${c.$1}: ${c.$2 ?? 0}',
                      style: GoogleFonts.poppins(
                          fontSize: 12, color: AppColors.textSecondary)),
                ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              TextButton.icon(
                onPressed: () => _showAddAdmin(s),
                icon: const Icon(Icons.person_add_alt, size: 18),
                label: const Text('Add Admin'),
              ),
              const Spacer(),
              TextButton.icon(
                onPressed: () => _toggleActive(s),
                icon: Icon(active ? Icons.pause_circle_outline : Icons.play_circle_outline,
                    size: 18, color: active ? AppColors.error : AppColors.success),
                label: Text(active ? 'Suspend' : 'Activate',
                    style: TextStyle(color: active ? AppColors.error : AppColors.success)),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Future<void> _toggleActive(Map<String, dynamic> s) async {
    // Suspending signs out everyone in the school, so it asks first (H-04).
    // Re-activating is harmless and stays one tap.
    if (s['is_active'] == true) {
      final ok = await showConfirmDialog(
        context,
        title: 'Suspend ${s['name']}?',
        message: 'Everyone at this school is signed out straight away and '
            "can't sign in until you activate it again. No data is deleted.",
        confirmLabel: 'Suspend',
      );
      if (!ok || !mounted) return;
    }
    try {
      await ref.read(apiClientProvider)
          .updateSchool(s['id'] as int, isActive: !(s['is_active'] == true));
      _snack('${s['name']} ${s['is_active'] == true ? 'suspended' : 'activated'}.');
      await _load();
    } catch (e) {
      _snack(_msg(e), error: true);
    }
  }

  /// Add a school, or with [school] correct one's name and contact details.
  Future<void> _showSchoolForm([Map<String, dynamic>? school]) async {
    final nameCtrl = TextEditingController(text: school?['name'] as String?);
    final emailCtrl = TextEditingController(text: school?['contact_email'] as String?);
    final phoneCtrl = TextEditingController(text: school?['contact_phone'] as String?);
    final ok = await showDialog<bool>(
      context: context,
      barrierDismissible: false, // a tap outside lost what was typed
      builder: (ctx) => _SubmitDialog(
        title: Text(school == null ? 'Add School' : 'Edit school',
            style: GoogleFonts.poppins(fontWeight: FontWeight.w700)),
        submitLabel: school == null ? 'Create' : 'Save',
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'School name *'), inputFormatters: const [CodePointLimit(200)]),
            const SizedBox(height: 8),
            TextField(controller: emailCtrl, keyboardType: TextInputType.emailAddress, autocorrect: false, decoration: const InputDecoration(labelText: 'Contact email'), inputFormatters: [LengthLimitingTextInputFormatter(255)]),
            const SizedBox(height: 8),
            TextField(controller: phoneCtrl, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Contact phone'), inputFormatters: [LengthLimitingTextInputFormatter(20)]),
          ],
        ),
        onSubmit: () async {
          if (nameCtrl.text.trim().isEmpty) return 'School name is required.';
          try {
            final api = ref.read(apiClientProvider);
            final name = nameCtrl.text.trim();
            final email = emailCtrl.text.trim();
            final phone = phoneCtrl.text.trim();
            if (school == null) {
              await api.createSchool(
                  name: name, contactEmail: email, contactPhone: phone);
            } else {
              await api.updateSchool(school['id'] as int,
                  name: name, contactEmail: email, contactPhone: phone);
            }
            return null;
          } catch (e) {
            return _msg(e);
          }
        },
      ),
    );
    if (ok != true) return;
    _snack(school == null ? 'School created.' : 'School saved.');
    await _load();
  }

  Future<void> _showAddAdmin(Map<String, dynamic> s) async {
    final userCtrl = TextEditingController();
    final mpinCtrl = TextEditingController();
    var hideMpin = true;
    final ok = await showDialog<bool>(
      context: context,
      barrierDismissible: false, // a tap outside lost what was typed
      builder: (ctx) => _SubmitDialog(
        title: Text('Add Admin — ${s['name']}',
            style: GoogleFonts.poppins(fontWeight: FontWeight.w700, fontSize: 16)),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: userCtrl,
              decoration: const InputDecoration(labelText: 'Admin username *'),
              inputFormatters: [FilteringTextInputFormatter.deny(RegExp(r'\s')), const CodePointLimit(100)],
            ),
            const SizedBox(height: 8),
            // The owner passes this MPIN on, so a typo they can't see locks the
            // new admin out.
            StatefulBuilder(
              builder: (_, setField) => TextField(
                controller: mpinCtrl,
                decoration: InputDecoration(
                  labelText: '6-digit MPIN *',
                  counterText: '',
                  suffixIcon: IconButton(
                    tooltip: hideMpin ? 'Show MPIN' : 'Hide MPIN',
                    onPressed: () => setField(() => hideMpin = !hideMpin),
                    icon: Icon(hideMpin
                        ? Icons.visibility_outlined
                        : Icons.visibility_off_outlined),
                  ),
                ),
                keyboardType: TextInputType.number,
                maxLength: 6,
                obscureText: hideMpin,
                inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              ),
            ),
          ],
        ),
        onSubmit: () async {
          if (userCtrl.text.trim().length < 3 || mpinCtrl.text.length != 6) {
            return 'Username (3+) and a 6-digit MPIN are required.';
          }
          try {
            await ref.read(apiClientProvider)
                .createSchoolAdmin(s['id'] as int, userCtrl.text.trim(), mpinCtrl.text);
            return null;
          } catch (e) {
            return _msg(e);
          }
        },
      ),
    );
    if (ok != true) return;
    _snack('Admin created for ${s['name']}.');
    await _load();
  }

  String _msg(Object e) => ownerApiErrorMessage(e);
}

/// A form dialog that submits in place. [onSubmit] returns null on success
/// (the dialog closes with `true`) or a message to show — and the dialog stays
/// open, so a rejected request (a duplicate name, a taken username) doesn't
/// throw away what the owner typed.
class _SubmitDialog extends StatefulWidget {
  final Widget title;
  final Widget content;
  final Future<String?> Function() onSubmit;
  final String submitLabel;

  const _SubmitDialog({
    required this.title,
    required this.content,
    required this.onSubmit,
    this.submitLabel = 'Create',
  });

  @override
  State<_SubmitDialog> createState() => _SubmitDialogState();
}

class _SubmitDialogState extends State<_SubmitDialog> {
  bool _busy = false;
  String? _error;

  Future<void> _submit() async {
    if (_busy) return;
    // With the keyboard up on a small phone an error is below the fold.
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _error = null;
    });
    final error = await widget.onSubmit();
    if (!mounted) return;
    if (error == null) {
      Navigator.pop(context, true);
    } else {
      setState(() {
        _busy = false;
        _error = error;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: widget.title,
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            widget.content,
            if (_error != null) ...[
              const SizedBox(height: 12),
              Text(_error!, style: const TextStyle(color: AppColors.error)),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _busy ? null : () => Navigator.pop(context, false),
          child: const Text('Cancel'),
        ),
        ElevatedButton(
          onPressed: _busy ? null : _submit,
          child: _busy
              ? const SizedBox(
                  width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : Text(widget.submitLabel),
        ),
      ],
    );
  }
}

/// Kept as the owner console's name for [apiErrorMessage], which grew out of it.
String ownerApiErrorMessage(Object e) => apiErrorMessage(e);
