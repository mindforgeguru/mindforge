import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../../../core/providers/school_grades_provider.dart';
import '../../../core/api/api_client.dart';
import '../../../core/models/user.dart';
import '../../../core/utils/unassigned_classes.dart';
import '../../../core/utils/removal_warning.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/constants.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../providers/admin_provider.dart';
import '../widgets/admin_scaffold.dart';
import '../../../core/widgets/school_logo.dart';
import '../../../core/utils/api_error.dart';
import 'package:mindforge/core/utils/text_limit.dart';
import 'package:mindforge/core/utils/unsaved_guard.dart';

/// Everything that lists people or is worked out from them. Payments, Reports
/// and Teachers kept a removed student or the old grade's fee until a manual
/// refresh (QA 2026-12-19).
void _usersChanged(ProviderContainer container) {
  container.invalidate(pendingUsersProvider);
  container.invalidate(allUsersProvider);
  container.invalidate(adminTeachersProvider);
  container.invalidate(feeSummariesProvider);
}

class AdminUsersScreen extends ConsumerStatefulWidget {
  const AdminUsersScreen({super.key});

  @override
  ConsumerState<AdminUsersScreen> createState() => _AdminUsersScreenState();
}

class _AdminUsersScreenState extends ConsumerState<AdminUsersScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabController;
  Timer? _refreshTimer;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);

    // Immediately refresh when screen opens
    WidgetsBinding.instance.addPostFrameCallback((_) {
      ref.invalidate(pendingUsersProvider);
    });

    // Refresh pending tab every 60 seconds automatically
    _refreshTimer = Timer.periodic(const Duration(minutes: 1), (_) {
      if (mounted) ref.invalidate(pendingUsersProvider);
    });

    // Also refresh when switching to the Pending tab,
    // and rebuild so the AppBar "Delete all pending" action reflects the tab.
    _tabController.addListener(() {
      if (_tabController.indexIsChanging) return;
      if (_tabController.index == 0) {
        ref.invalidate(pendingUsersProvider);
      }
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _refreshTimer?.cancel();
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _deleteAllPending() async {
    final pending = ref.read(pendingUsersProvider).asData?.value ?? const [];
    if (pending.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
        content: Text('No pending users to delete.'),
      ));
      return;
    }
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Delete all pending users?'),
        content: Text(
          'This permanently removes ${pending.length} pending sign-up '
          'request${pending.length == 1 ? '' : 's'}. Approved users are not affected.',
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.error),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete all'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    try {
      final api = ref.read(apiClientProvider);
      final count = await api.deleteAllPendingUsers();
      ref.invalidate(pendingUsersProvider);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Deleted $count pending user${count == 1 ? '' : 's'}.'),
          backgroundColor: AppColors.error,
        ));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Error: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final pendingCount =
        ref.watch(pendingUsersProvider).asData?.value.length ?? 0;
    return AdminScaffold(
      showMobileBottomNav: false,
      appBar: AppBar(
        title: const Text('Users'),
        actions: [
          if (_tabController.index == 0 && pendingCount > 0)
            IconButton(
              icon: const Icon(Icons.delete_sweep_outlined),
              tooltip: 'Delete all pending',
              onPressed: _deleteAllPending,
            ),
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh',
            onPressed: () {
              ref.invalidate(pendingUsersProvider);
              ref.invalidate(allUsersProvider);
            },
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
        bottom: TabBar(
          controller: _tabController,
          labelColor: Colors.white,
          unselectedLabelColor: Colors.white60,
          indicatorColor: AppColors.accent,
          tabs: const [
            Tab(text: 'Pending Approval'),
            Tab(text: 'Active Users'),
          ],
        ),
      ),
      body: SafeArea(
        top: false,
        bottom: true,
        child: TabBarView(
          controller: _tabController,
          children: const [
            _PendingUsersTab(),
            _ActiveUsersTab(),
          ],
        ),
      ),
    );
  }
}

class _PendingUsersTab extends ConsumerWidget {
  const _PendingUsersTab();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final usersAsync = ref.watch(pendingUsersProvider);

    return RefreshIndicator(
      onRefresh: () async => ref.invalidate(pendingUsersProvider),
      color: AppColors.primary,
      child: usersAsync.when(
        loading: () => const ShimmerList(),
        error: (e, _) => ListView(
          children: [
            const SizedBox(height: 80),
            ErrorView(error: e, onRetry: () => ref.invalidate(pendingUsersProvider)),
          ],
        ),
        data: (users) {
          if (users.isEmpty) {
            return ListView(
              children: const [
                SizedBox(height: 80),
                Center(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(Icons.check_circle_outline,
                          size: 64, color: AppColors.success),
                      SizedBox(height: 16),
                      Text('No pending approvals',
                          style: TextStyle(fontSize: 18)),
                      SizedBox(height: 8),
                      Text('Pull down to refresh',
                          style: TextStyle(
                              fontSize: 13, color: AppColors.textMuted)),
                    ],
                  ),
                ),
              ],
            );
          }
          return ListView.separated(
            padding: EdgeInsets.fromLTRB(16, 16, 16,
                16 + MediaQuery.of(context).padding.bottom + 72),
            itemCount: users.length,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (ctx, i) => _PendingUserTile(
                key: ValueKey(users[i].id), user: users[i]),
          );
        },
      ),
    );
  }
}

/// What someone signed up with, for the admin deciding on the request. The card
/// used to give only the name and role, so a wrong grade or a stranger's child
/// was approved unseen (QA 2026-12-19).
List<String> signUpDetails(UserModel user) {
  String subjects(List<String>? list) => (list ?? const <String>[])
      .map((s) => s == 'ai'
          ? 'AI'
          : s.isEmpty ? s : '${s[0].toUpperCase()}${s.substring(1)}')
      .join(', ');
  final extra = subjects(user.additionalSubjects);
  final teaches = subjects(user.teachableSubjects);
  final kids = user.studentUsernames;
  return [
    if (user.grade != null)
      'Grade ${user.grade}${extra.isEmpty ? '' : ' · $extra'}',
    if (user.role == 'student' && user.parentUsername != null)
      'Parent: ${user.parentUsername}',
    if (user.role == 'parent' && kids.isNotEmpty)
      '${kids.length > 1 ? 'Students' : 'Student'}: ${kids.join(', ')}',
    if (teaches.isNotEmpty) 'Teaches: $teaches',
    if ((user.phone ?? '').isNotEmpty) 'Phone: ${user.phone}',
    if ((user.email ?? '').isNotEmpty) 'Email: ${user.email}',
  ];
}

class _PendingUserTile extends ConsumerStatefulWidget {
  final UserModel user;
  const _PendingUserTile({super.key, required this.user});

  @override
  ConsumerState<_PendingUserTile> createState() => _PendingUserTileState();
}

class _PendingUserTileState extends ConsumerState<_PendingUserTile> {
  bool _approving = false;

  @override
  Widget build(BuildContext context) {
    final user = widget.user;
    return Container(
      decoration: mindForgeCardDecoration(
          color: AppColors.warning.withValues(alpha: 0.04)),
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: _roleColor(user.role).withValues(alpha: 0.15),
          child: Text(
            user.username[0].toUpperCase(),
            style: TextStyle(
                color: _roleColor(user.role), fontWeight: FontWeight.bold),
          ),
        ),
        title: Text(user.username,
            style: const TextStyle(fontWeight: FontWeight.bold)),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(user.role.toUpperCase(),
                style: TextStyle(
                    color: _roleColor(user.role),
                    fontWeight: FontWeight.bold,
                    fontSize: 11)),
            for (final line in signUpDetails(user))
              Text(line, style: const TextStyle(fontSize: 12)),
            Text('Registered: ${DateFormat('dd MMM yyyy').format(user.createdAt)}',
                style: const TextStyle(fontSize: 11, color: AppColors.textMuted)),
          ],
        ),
        trailing: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            ElevatedButton(
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.success,
                padding:
                    const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              ),
              onPressed: _approving ? null : () => _approveUser(user),
              child: const Text('Approve', style: TextStyle(fontSize: 12)),
            ),
            const SizedBox(width: 6),
            IconButton(
              tooltip: 'Reject & delete',
              icon: const Icon(Icons.delete_outline),
              color: AppColors.error,
              visualDensity: VisualDensity.compact,
              onPressed:
                  _approving ? null : () => _rejectUser(context, ref, user),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _approveUser(UserModel user) async {
    // Two taps can land before the button is redrawn as disabled.
    if (_approving) return;
    // Both outlive this card, which goes once the list reloads.
    final messenger = ScaffoldMessenger.of(context);
    final container = ProviderScope.containerOf(context, listen: false);
    setState(() => _approving = true);
    String message;
    var ok = false;
    try {
      await ref.read(apiClientProvider).approveUser(user.id);
      ok = true;
      message = '${user.username} approved!';
    } catch (e) {
      // Without this a refusal (a look-alike username, a request another admin
      // already handled) showed nothing at all.
      message = apiErrorMessage(e);
    }
    _usersChanged(container);
    // Once approved it stays off: this card shows until the list reloads, and a
    // second tap would answer "already approved".
    if (mounted && !ok) setState(() => _approving = false);
    messenger.showSnackBar(SnackBar(
      content: Text(message),
      backgroundColor: ok ? AppColors.success : AppColors.error,
    ));
  }

  Future<void> _rejectUser(
      BuildContext context, WidgetRef ref, UserModel user) async {
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Delete pending user?'),
        content: Text(
            'Permanently delete the sign-up request for "${user.username}" '
            '(${user.role})? This cannot be undone.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel')),
          ElevatedButton(
            style:
                ElevatedButton.styleFrom(backgroundColor: AppColors.error),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      final api = ref.read(apiClientProvider);
      await api.deletePendingUser(user.id);
      ref.invalidate(pendingUsersProvider);
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Deleted ${user.username}.'),
          backgroundColor: AppColors.error,
        ));
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Error: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    }
  }

  Color _roleColor(String role) {
    switch (role) {
      case 'teacher':
        return AppColors.secondary;
      case 'student':
        return AppColors.primary;
      case 'parent':
        return AppColors.accent;
      case 'admin':
        return AppColors.primaryDark;
      default:
        return AppColors.textSecondary;
    }
  }
}

// ── Edit User Bottom Sheet ────────────────────────────────────────────────────

class _EditUserSheet extends StatefulWidget {
  final UserModel user;
  final Future<void> Function(Map<String, dynamic>) onSave;
  // The school's grades: the sheet listed a fixed 8, 9 and 10.
  final List<int> grades;

  const _EditUserSheet(
      {required this.user, required this.onSave, required this.grades});

  @override
  State<_EditUserSheet> createState() => _EditUserSheetState();
}

const _kAllSubjects = ['economics', 'computer', 'ai'];

class _EditUserSheetState extends State<_EditUserSheet>
    with UnsavedChangesGuard {
  @override
  bool get hasUnsavedChanges {
    final u = widget.user;
    bool differs(Set<String> now, List<String>? was) =>
        now.length != (was ?? const []).toSet().length ||
        !now.containsAll(was ?? const []);
    return _usernameCtrl.text.trim() != u.username ||
        _phoneCtrl.text.trim() != (u.phone ?? '') ||
        _emailCtrl.text.trim() != (u.email ?? '') ||
        _parentUsernameCtrl.text.trim() != (u.parentUsername ?? '') ||
        _studentUsernameCtrl.text.trim() !=
            (_hasSiblings ? '' : (u.studentUsername ?? '')) ||
        _selectedRole != u.role ||
        _selectedGrade != u.grade ||
        _mpinIndex > 0 ||
        differs(_selectedTeachableSubjects, u.teachableSubjects) ||
        differs(_selectedAdditionalSubjects, u.additionalSubjects);
  }

  @override
  String get unsavedMessage =>
      "Your changes to ${widget.user.username} haven't been saved yet.";

  late final TextEditingController _usernameCtrl;
  late final TextEditingController _phoneCtrl;
  late final TextEditingController _emailCtrl;
  late final TextEditingController _parentUsernameCtrl;
  late final TextEditingController _parentMpinCtrl;
  late final TextEditingController _studentUsernameCtrl;
  bool get _hasSiblings => widget.user.studentUsernames.length > 1;
  late String _selectedRole;
  late int? _selectedGrade;
  late Set<String> _selectedTeachableSubjects;
  late Set<String> _selectedAdditionalSubjects;
  final List<String> _mpin = ['', '', '', '', '', ''];
  int _mpinIndex = 0;
  bool _saving = false;
  bool _showMpinReset = false;

  @override
  void initState() {
    super.initState();
    _usernameCtrl = TextEditingController(text: widget.user.username);
    _phoneCtrl = TextEditingController(text: widget.user.phone ?? '');
    _emailCtrl = TextEditingController(text: widget.user.email ?? '');
    _parentUsernameCtrl = TextEditingController(text: widget.user.parentUsername ?? '');
    _parentMpinCtrl = TextEditingController();
    // With siblings the field links one more student; showing one child in it
    // made clearing it look like unlinking that child when it unlinked all.
    _studentUsernameCtrl = TextEditingController(
        text: _hasSiblings ? '' : (widget.user.studentUsername ?? ''));
    _selectedRole = widget.user.role;
    _selectedGrade = widget.user.grade;
    _selectedTeachableSubjects = Set.from(widget.user.teachableSubjects ?? []);
    _selectedAdditionalSubjects = Set.from(widget.user.additionalSubjects ?? []);
  }

  @override
  void dispose() {
    _usernameCtrl.dispose();
    _phoneCtrl.dispose();
    _emailCtrl.dispose();
    _parentUsernameCtrl.dispose();
    _parentMpinCtrl.dispose();
    _studentUsernameCtrl.dispose();
    super.dispose();
  }

  void _tapDigit(String d) {
    if (_mpinIndex >= 6) return;
    setState(() {
      _mpin[_mpinIndex] = d;
      _mpinIndex++;
    });
  }

  void _tapDelete() {
    if (_mpinIndex == 0) return;
    setState(() {
      _mpinIndex--;
      _mpin[_mpinIndex] = '';
    });
  }

  // Shown inside the sheet. A snackbar from here went to the page's Scaffold,
  // underneath the sheet, so every refusal ("Username already taken.", a role
  // change that isn't allowed) was invisible and Save looked like it did nothing.
  String? _error;

  void _showError(String message) => setState(() => _error = message);

  Future<void> _save() async {
    if (_saving) return;
    setState(() => _error = null);
    final newUsername = _usernameCtrl.text.trim();
    if (newUsername.isEmpty) {
      _showError('Username cannot be empty.');
      return;
    }
    final newMpin = _mpin.join();
    if (_showMpinReset && newMpin.length < 6) {
      _showError('Enter a complete 6-digit MPIN.');
      return;
    }

    final data = <String, dynamic>{};
    if (newUsername != widget.user.username) data['username'] = newUsername;
    if (_selectedRole != widget.user.role) data['role'] = _selectedRole;

    final newPhone = _phoneCtrl.text.trim();
    if (newPhone != (widget.user.phone ?? '')) data['phone'] = newPhone;

    final newEmail = _emailCtrl.text.trim();
    if (newEmail != (widget.user.email ?? '')) data['email'] = newEmail;
    if (_selectedRole == 'student' && _selectedGrade != widget.user.grade) {
      data['grade'] = _selectedGrade;
    }
    if (_showMpinReset && newMpin.length == 6) data['new_mpin'] = newMpin;
    // Teacher subjects
    if (_selectedRole == 'teacher') {
      final orig = Set.from(widget.user.teachableSubjects ?? []);
      if (!orig.containsAll(_selectedTeachableSubjects) ||
          !_selectedTeachableSubjects.containsAll(orig)) {
        data['teachable_subjects'] = _selectedTeachableSubjects.toList();
      }
    }
    // Student additional subjects
    if (_selectedRole == 'student') {
      final orig = Set.from(widget.user.additionalSubjects ?? []);
      if (!orig.containsAll(_selectedAdditionalSubjects) ||
          !_selectedAdditionalSubjects.containsAll(orig)) {
        data['additional_subjects'] = _selectedAdditionalSubjects.toList();
      }
    }
    // Parent field for students:
    // - If a parent is already linked → renaming the parent user
    // - If no parent linked yet → linking to an existing parent account
    //   (or creating one when the typed username has no matching account)
    if (_selectedRole == 'student') {
      final newParent = _parentUsernameCtrl.text.trim();
      final hasLinkedParent = widget.user.parentUserId != null;
      if (hasLinkedParent) {
        // Rename the linked parent user (different API call)
        if (newParent.isNotEmpty && newParent != (widget.user.parentUsername ?? '')) {
          data['_rename_parent_id'] = widget.user.parentUserId;
          data['_rename_parent_to'] = newParent;
        }
      } else {
        // Link to an existing parent account by username — or create one
        // if no such parent exists yet. A 6-digit MPIN is required when
        // creating; admins can leave it blank to attempt linking only.
        if (newParent != (widget.user.parentUsername ?? '')) {
          data['parent_username'] = newParent; // empty string = unlink
          final newParentMpin = _parentMpinCtrl.text.trim();
          if (newParent.isNotEmpty && newParentMpin.isNotEmpty) {
            if (newParentMpin.length != 6 ||
                int.tryParse(newParentMpin) == null) {
              _showError("Parent's MPIN must be 6 digits.");
              return;
            }
            data['parent_mpin'] = newParentMpin;
          }
        }
      }
    }
    // Include student_username if this is a parent and the value changed
    if (_selectedRole == 'parent') {
      final newStudent = _studentUsernameCtrl.text.trim();
      if (_hasSiblings
          ? newStudent.isNotEmpty
          : newStudent != (widget.user.studentUsername ?? '')) {
        data['student_username'] = newStudent; // empty string = unlink
      }
    }

    if (data.isEmpty) {
      Navigator.pop(context);
      return;
    }

    setState(() => _saving = true);
    try {
      await widget.onSave(data);
      if (mounted) Navigator.pop(context, data);
    } on DioException catch (e) {
      if (mounted) {
        // Surface the backend's `detail` message instead of the raw Dio
        // stack trace. FastAPI returns two shapes:
        //   - HTTPException: detail is a plain string
        //   - Pydantic validation (422): detail is a List of {loc, msg, ...}
        final body = e.response?.data;
        String message;
        if (body is Map && body['detail'] is String) {
          message = body['detail'] as String;
        } else if (body is Map && body['detail'] is List) {
          final parts = <String>[];
          for (final item in body['detail'] as List) {
            if (item is Map && item['msg'] is String) {
              var msg = item['msg'] as String;
              // Pydantic prefixes field validators with "Value error, ".
              if (msg.startsWith('Value error, ')) {
                msg = msg.substring('Value error, '.length);
              }
              parts.add(msg);
            }
          }
          message = parts.isEmpty
              ? apiErrorMessage(e)
              : parts.join('\n');
        } else if (body is Map && body['detail'] != null) {
          message = body['detail'].toString();
        } else {
          message = apiErrorMessage(e);
        }
        _showError(message);
      }
    } catch (e) {
      if (mounted) {
        _showError('Error: ${apiErrorMessage(e)}');
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final bottom = MediaQuery.of(context).viewInsets.bottom;

    return guardUnsavedPopup(saving: _saving, child: FrozenWhileSaving(
      saving: _saving,
      child: Container(
      decoration: const BoxDecoration(
        color: AppColors.background,
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      padding: EdgeInsets.fromLTRB(24, 20, 24, 24 + bottom),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                      Icon(Icons.edit_outlined, color: AppColors.primary),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Edit  ${widget.user.username}',
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                  ),
                ),
                const SizedBox(width: 8),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: AppColors.primary.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    widget.user.role.toUpperCase(),
                    style:       TextStyle(
                        fontSize: 10,
                        fontWeight: FontWeight.bold,
                        color: AppColors.primary),
                  ),
                ),
                IconButton(
                  tooltip: 'Close',
                  icon: const Icon(Icons.close),
                  onPressed: () => Navigator.maybePop(context), // asks first
                ),
              ],
            ),
            const SizedBox(height: 20),

            // Username
            TextField(
              controller: _usernameCtrl,
              decoration: const InputDecoration(
                labelText: 'Username',
                prefixIcon: Icon(Icons.person_outline),
                isDense: true,
              ),
              inputFormatters: [FilteringTextInputFormatter.deny(RegExp(r'\s')), const CodePointLimit(100)],
            ),

            const SizedBox(height: 14),

            // Phone
            TextField(
              controller: _phoneCtrl,
              decoration: const InputDecoration(
                labelText: 'Phone Number',
                prefixIcon: Icon(Icons.phone_outlined),
                isDense: true,
                hintText: 'Leave empty to clear',
              ),
              keyboardType: TextInputType.phone,
              textInputAction: TextInputAction.next,
            ),

            const SizedBox(height: 14),

            // Email
            TextField(
              controller: _emailCtrl,
              decoration: const InputDecoration(
                labelText: 'Email',
                prefixIcon: Icon(Icons.email_outlined),
                isDense: true,
                hintText: 'Leave empty to clear',
              ),
              keyboardType: TextInputType.emailAddress,
              textInputAction: TextInputAction.next,
            ),

            const SizedBox(height: 14),

            // Role
            DropdownButtonFormField<String>(
              initialValue: _selectedRole,
              decoration: const InputDecoration(
                labelText: 'Role',
                prefixIcon: Icon(Icons.badge_outlined),
                isDense: true,
              ),
              items: const [
                DropdownMenuItem(value: 'student', child: Text('Student')),
                DropdownMenuItem(value: 'teacher', child: Text('Teacher')),
                DropdownMenuItem(value: 'parent', child: Text('Parent')),
              ],
              onChanged: (v) => setState(() {
                _selectedRole = v ?? _selectedRole;
                if (_selectedRole != 'student') _selectedGrade = null;
                if (_selectedRole == 'student' && _selectedGrade == null) {
                  _selectedGrade = widget.grades.first;
                }
              }),
            ),

            // Teachable subjects (teachers only)
            if (_selectedRole == 'teacher') ...[
              const SizedBox(height: 14),
              Row(
                children: [
                  const Text('Teachable Subjects',
                      style: TextStyle(fontSize: 12, color: AppColors.textSecondary, fontWeight: FontWeight.w600)),
                  const Spacer(),
                  Text('${_selectedTeachableSubjects.length} selected',
                      style: const TextStyle(fontSize: 11, color: AppColors.textMuted)),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 4,
                // Plus any older names already on the teacher (from before
                // subjects were checked), so the admin can see and remove them
                // rather than carrying them along unseen.
                children: [
                  ...AppConstants.subjects,
                  ...(widget.user.teachableSubjects ?? const <String>[])
                      .where((s) => !AppConstants.subjects.contains(s)),
                ].map((s) {
                  final selected = _selectedTeachableSubjects.contains(s);
                  return FilterChip(
                    label: Text(s, style: const TextStyle(fontSize: 12)),
                    selected: selected,
                    onSelected: (v) => setState(() {
                      if (v) {
                        _selectedTeachableSubjects.add(s);
                      } else {
                        _selectedTeachableSubjects.remove(s);
                      }
                    }),
                    selectedColor: AppColors.secondary.withValues(alpha: 0.18),
                    checkmarkColor: AppColors.secondary,
                    labelStyle: TextStyle(
                      color: selected ? AppColors.secondary : AppColors.textPrimary,
                      fontWeight: selected ? FontWeight.w600 : FontWeight.normal,
                    ),
                  );
                }).toList(),
              ),
            ],

            // Grade + Parent username (students only)
            if (_selectedRole == 'student') ...[
              const SizedBox(height: 14),
              DropdownButtonFormField<int>(
                initialValue: _selectedGrade,
                decoration: const InputDecoration(
                  labelText: 'Grade',
                  prefixIcon: Icon(Icons.school_outlined),
                  isDense: true,
                ),
                items: [
                  for (final g
                      in pickableGrades(widget.grades, keep: _selectedGrade))
                    DropdownMenuItem(value: g, child: Text('Grade $g')),
                ],
                onChanged: (v) => setState(() => _selectedGrade = v),
              ),
              const SizedBox(height: 14),
              const Text('Additional Subjects',
                  style: TextStyle(fontSize: 12, color: AppColors.textSecondary, fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: _kAllSubjects.map((s) {
                  final selected = _selectedAdditionalSubjects.contains(s);
                  return FilterChip(
                    label: Text(s == 'ai' ? 'AI' : s[0].toUpperCase() + s.substring(1)),
                    selected: selected,
                    onSelected: (v) => setState(() {
                      if (v) {
                        _selectedAdditionalSubjects.add(s);
                      } else {
                        _selectedAdditionalSubjects.remove(s);
                      }
                    }),
                    selectedColor: AppColors.primary.withValues(alpha: 0.2),
                    checkmarkColor: AppColors.primary,
                    // The default is white, unreadable on this pale fill.
                    labelStyle: TextStyle(color: AppColors.primary),
                  );
                }).toList(),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: _parentUsernameCtrl,
                decoration: InputDecoration(
                  labelText: widget.user.parentUserId != null
                      ? "Parent's Username (rename)"
                      : "Link or Create Parent Account",
                  prefixIcon: const Icon(Icons.family_restroom),
                  isDense: true,
                  helperText: widget.user.parentUserId != null
                      ? 'Change to rename the parent\'s login username.'
                      : 'If an account with this username already exists it will be linked, '
                          'otherwise a new parent account is created with the MPIN below.',
                  helperMaxLines: 3,
                ),
                inputFormatters: [FilteringTextInputFormatter.deny(RegExp(r'\s'))],
              ),
              if (widget.user.parentUserId == null) ...[
                const SizedBox(height: 10),
                TextField(
                  controller: _parentMpinCtrl,
                  keyboardType: TextInputType.number,
                  maxLength: 6,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: "Parent's 6-digit MPIN (only if creating new)",
                    prefixIcon: Icon(Icons.lock_outline),
                    isDense: true,
                    counterText: '',
                    helperText:
                        'Required only if no account exists with the username above. '
                        'Avoid all-same-digit (000000), sequences (123456) and '
                        'repeated patterns (121212).',
                    helperMaxLines: 4,
                  ),
                  inputFormatters: [
                    FilteringTextInputFormatter.digitsOnly,
                    LengthLimitingTextInputFormatter(6),
                  ],
                ),
              ],
            ],

            // Student username (parents only)
            if (_selectedRole == 'parent') ...[
              const SizedBox(height: 14),
              TextField(
                controller: _studentUsernameCtrl,
                decoration: InputDecoration(
                  labelText: _hasSiblings
                      ? 'Link another student'
                      : "Student's Username",
                  prefixIcon: const Icon(Icons.school_outlined),
                  isDense: true,
                  helperText: _hasSiblings
                      ? 'Linked: ${widget.user.studentUsernames.join(', ')}'
                      : 'Enter student username to link. Leave empty to unlink.',
                  helperMaxLines: 3,
                ),
                inputFormatters: [FilteringTextInputFormatter.deny(RegExp(r'\s'))],
              ),
            ],

            const SizedBox(height: 16),

            // MPIN reset toggle
            InkWell(
              onTap: () => setState(() {
                _showMpinReset = !_showMpinReset;
                if (!_showMpinReset) {
                  for (int i = 0; i < 6; i++) {
                    _mpin[i] = '';
                  }
                  _mpinIndex = 0;
                }
              }),
              borderRadius: BorderRadius.circular(10),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                decoration: BoxDecoration(
                  color: _showMpinReset
                      ? AppColors.warning.withValues(alpha: 0.08)
                      : AppColors.surface,
                  border: Border.all(
                    color: _showMpinReset
                        ? AppColors.warning
                        : AppColors.divider,
                  ),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Row(
                  children: [
                    Icon(Icons.lock_reset_outlined,
                        color: _showMpinReset
                            ? AppColors.warning
                            : AppColors.textMuted,
                        size: 18),
                    const SizedBox(width: 8),
                    Text(
                      'Reset MPIN',
                      style: TextStyle(
                        color: _showMpinReset
                            ? AppColors.warning
                            : AppColors.textSecondary,
                        fontWeight: _showMpinReset
                            ? FontWeight.bold
                            : FontWeight.normal,
                      ),
                    ),
                    const Spacer(),
                    Icon(
                      _showMpinReset
                          ? Icons.keyboard_arrow_up
                          : Icons.keyboard_arrow_down,
                      color: AppColors.textMuted,
                    ),
                  ],
                ),
              ),
            ),

            if (_showMpinReset) ...[
              const SizedBox(height: 14),
              const Text(
                'New 6-digit MPIN',
                style: TextStyle(
                    fontSize: 12,
                    color: AppColors.textSecondary,
                    fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 8),
              // PIN dots
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: List.generate(6, (i) {
                  final filled = _mpin[i].isNotEmpty;
                  final active = i == _mpinIndex;
                  return Container(
                    margin: const EdgeInsets.symmetric(horizontal: 5),
                    width: 36,
                    height: 42,
                    decoration: BoxDecoration(
                      color: filled
                          ? AppColors.primary.withValues(alpha: 0.12)
                          : AppColors.surface,
                      border: Border.all(
                        color: active ? AppColors.primary : AppColors.divider,
                        width: active ? 2 : 1,
                      ),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Center(
                      child: filled
                          ? Container(
                              width: 10,
                              height: 10,
                              decoration:       BoxDecoration(
                                color: AppColors.primary,
                                shape: BoxShape.circle,
                              ),
                            )
                          : null,
                    ),
                  );
                }),
              ),
              const SizedBox(height: 10),
              // Numpad
              ...[
                ['1', '2', '3'],
                ['4', '5', '6'],
                ['7', '8', '9'],
                ['', '0', '⌫'],
              ].map(
                (row) => Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: row.map((key) {
                      if (key.isEmpty) {
                        return const SizedBox(width: 80, height: 48);
                      }
                      final isDel = key == '⌫';
                      return GestureDetector(
                        onTap: () {
                          HapticFeedback.lightImpact();
                          isDel ? _tapDelete() : _tapDigit(key);
                        },
                        child: Container(
                          width: 80,
                          height: 48,
                          margin: const EdgeInsets.symmetric(horizontal: 4),
                          decoration: BoxDecoration(
                            color: isDel
                                ? AppColors.error.withValues(alpha: 0.08)
                                : AppColors.surface,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: AppColors.divider),
                          ),
                          child: Center(
                            child: Text(
                              key,
                              // Read as the symbol "⌫".
                              semanticsLabel: isDel ? 'Delete last digit' : null,
                              style: TextStyle(
                                fontSize: isDel ? 14 : 18,
                                fontWeight: FontWeight.w700,
                                color: isDel
                                    ? AppColors.error
                                    : AppColors.textPrimary,
                              ),
                            ),
                          ),
                        ),
                      );
                    }).toList(),
                  ),
                ),
              ),
            ],

            const SizedBox(height: 20),

            if (_error != null) ...[
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppColors.error.withValues(alpha: 0.08),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.error.withValues(alpha: 0.4)),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(Icons.error_outline, color: AppColors.error, size: 20),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(_error!,
                          style: const TextStyle(color: AppColors.error, fontSize: 13)),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
            ],

            // Save button
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _saving ? null : _save,
                child: _saving
                    ? const SizedBox(
                        height: 20,
                        width: 20,
                        child: CircularProgressIndicator(
                            strokeWidth: 2, color: Colors.white),
                      )
                    : const Text('Save Changes'),
              ),
            ),
          ],
        ),
      ),
      ),
    ));
  }
}

class _ActiveUsersTab extends ConsumerStatefulWidget {
  const _ActiveUsersTab();

  @override
  ConsumerState<_ActiveUsersTab> createState() => _ActiveUsersTabState();
}

class _ActiveUsersTabState extends ConsumerState<_ActiveUsersTab> {
  String _selectedRole = 'student';
  int? _selectedGrade;

  bool get _needsGrade =>
      _selectedRole == 'student' || _selectedRole == 'parent';

  @override
  Widget build(BuildContext context) {
    final providerParam = (
      _selectedRole,
      _needsGrade ? _selectedGrade : null,
    );
    final usersAsync = ref.watch(allUsersProvider(providerParam));

    return Column(
      children: [
        // ── Filters ──────────────────────────────────────────────────────
        Container(
          padding: const EdgeInsets.all(16),
          color: AppColors.cardBackground,
          child: Column(
            children: [
              DropdownButtonFormField<String>(
                initialValue: _selectedRole,
                decoration: const InputDecoration(
                  labelText: 'User Type',
                  prefixIcon: Icon(Icons.badge_outlined),
                  isDense: true,
                ),
                items: const [
                  DropdownMenuItem(value: 'student', child: Text('Student')),
                  DropdownMenuItem(value: 'teacher', child: Text('Teacher')),
                  DropdownMenuItem(value: 'parent', child: Text('Parent')),
                ],
                onChanged: (v) => setState(() {
                  _selectedRole = v ?? 'student';
                  _selectedGrade = null;
                }),
              ),
              if (_needsGrade) ...[
                const SizedBox(height: 10),
                DropdownButtonFormField<int?>(
                  initialValue: _selectedGrade,
                  decoration: const InputDecoration(
                    labelText: 'Grade',
                    prefixIcon: Icon(Icons.school_outlined),
                    isDense: true,
                  ),
                  // The school's grades: it listed 8, 9 and 10 at a school
                  // teaching only 9 and 10.
                  items: [
                    const DropdownMenuItem(
                        value: null, child: Text('All Grades')),
                    for (final g in pickableGrades(
                        ref.watch(schoolGradesProvider),
                        keep: _selectedGrade))
                      DropdownMenuItem(value: g, child: Text('Grade $g')),
                  ],
                  onChanged: (v) => setState(() => _selectedGrade = v),
                ),
              ],
            ],
          ),
        ),

        // ── User list ─────────────────────────────────────────────────────
        Expanded(
          child: usersAsync.when(
            loading: () => const ShimmerList(),
            error: (e, _) => ErrorView(
              error: e,
              onRetry: () => ref.invalidate(allUsersProvider(providerParam)),
            ),
            data: (users) {
              if (users.isEmpty) {
                return Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.people_outline,
                          size: 56, color: AppColors.textMuted),
                      const SizedBox(height: 12),
                      Text(
                        _needsGrade && _selectedGrade == null
                            ? 'Select a grade to view ${_selectedRole}s.'
                            : 'No ${_selectedRole}s found.',
                        style: const TextStyle(
                            color: AppColors.textSecondary),
                      ),
                    ],
                  ),
                );
              }
              return ListView.separated(
                padding: EdgeInsets.fromLTRB(16, 16, 16,
                    16 + MediaQuery.of(context).padding.bottom + 72),
                itemCount: users.length,
                separatorBuilder: (_, __) => const SizedBox(height: 8),
                itemBuilder: (ctx, i) => _ActiveUserTile(
                  key: ValueKey(users[i].id),
                  user: users[i],
                  providerParam: providerParam,
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

class _ActiveUserTile extends ConsumerStatefulWidget {
  final UserModel user;
  final (String?, int?) providerParam;

  const _ActiveUserTile({
    super.key,
    required this.user,
    required this.providerParam,
  });

  @override
  ConsumerState<_ActiveUserTile> createState() => _ActiveUserTileState();
}

class _ActiveUserTileState extends ConsumerState<_ActiveUserTile> {
  late bool _isActive;
  bool _toggling = false;

  @override
  void initState() {
    super.initState();
    _isActive = widget.user.isActive;
  }

  @override
  void didUpdateWidget(_ActiveUserTile old) {
    super.didUpdateWidget(old);
    // A reloaded list wins (a parent goes inactive with their child).
    if (old.user.isActive != widget.user.isActive) {
      _isActive = widget.user.isActive;
    }
  }

  Color _roleColor(String role) {
    switch (role) {
      case 'teacher':
        return AppColors.secondary;
      case 'student':
        return AppColors.primary;
      case 'parent':
        return AppColors.accent;
      case 'admin':
        return AppColors.primaryDark;
      default:
        return AppColors.textSecondary;
    }
  }

  Future<void> _toggleActive(bool newValue) async {
    if (_toggling) return;
    if (widget.user.role == 'admin') return;

    // Warn when deactivating a student that parent will also be deactivated
    if (!newValue && widget.user.role == 'student' &&
        widget.user.parentUserId != null) {
      final confirmed = await showDialog<bool>(
        context: context,
      useRootNavigator: false,
        builder: (_) => AlertDialog(
          title: const Text('Deactivate Student'),
          content: const Text(
              'Deactivating this student will also deactivate their linked parent account, '
              'unless the parent has another active child. Reactivating the student '
              'brings the parent back. Continue?'),
          actions: [
            TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('Cancel')),
            ElevatedButton(
              style: ElevatedButton.styleFrom(
                  backgroundColor: AppColors.error),
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Deactivate'),
            ),
          ],
        ),
      );
      if (confirmed != true) return;
    }

    // A teacher's upcoming classes stay on the timetable with no teacher.
    if (!newValue && widget.user.role == 'teacher') {
      final warning = upcomingClassesWarning(
          widget.user.username, await _upcomingClasses());
      if (!mounted) return;
      if (warning != null) {
        final confirmed = await showDialog<bool>(
          context: context,
          useRootNavigator: false,
          builder: (_) => AlertDialog(
            title: const Text('Deactivate Teacher'),
            content: Text(warning),
            actions: [
              TextButton(
                  onPressed: () => Navigator.pop(context, false),
                  child: const Text('Cancel')),
              ElevatedButton(
                style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.error),
                onPressed: () => Navigator.pop(context, true),
                child: const Text('Deactivate'),
              ),
            ],
          ),
        );
        if (confirmed != true) return;
      }
    }

    if (!mounted) return;
    final container = ProviderScope.containerOf(context, listen: false);
    setState(() => _toggling = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.setUserActive(widget.user.id, newValue);
      _usersChanged(container);
      if (!mounted) return;
      setState(() => _isActive = newValue);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(newValue
              ? '${widget.user.username} activated.'
              : '${widget.user.username} deactivated.'),
          backgroundColor:
              newValue ? AppColors.success : AppColors.warning,
        ));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Error: ${apiErrorMessage(e)}'),
          backgroundColor: AppColors.error,
        ));
      }
    } finally {
      if (mounted) setState(() => _toggling = false);
    }
  }

  Future<void> _openEditSheet() async {
    final container = ProviderScope.containerOf(context, listen: false);
    final result = await showModalBottomSheet<Map<String, dynamic>?>(
      context: context,
      isScrollControlled: true,
      // A drag closes the sheet without asking about unsaved changes.
      enableDrag: false,
      // Clear of the status bar: on a small phone it fills the screen.
      useSafeArea: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _EditUserSheet(
        user: widget.user,
        grades: ref.read(schoolGradesProvider),
        onSave: (changes) async {
          // A copy: removing the parent's keys from the sheet's own map left
          // the message below saying "No changes made." after a rename.
          final data = {...changes};
          final api = ref.read(apiClientProvider);
          // Extract parent-rename keys — handled separately
          final parentId = data.remove('_rename_parent_id') as int?;
          final parentNewName = data.remove('_rename_parent_to') as String?;
          // Save the student/teacher/parent's own changes
          if (data.isNotEmpty) {
            await api.editUser(widget.user.id, data);
          }
          // Rename the linked parent user if requested
          if (parentId != null && parentNewName != null && parentNewName.isNotEmpty) {
            await api.editUser(parentId, {'username': parentNewName});
          }
          _usersChanged(container);
        },
      ),
    );
    if (result != null && mounted) {
      // Build a human-readable summary of what changed
      final changes = <String>[];
      if (result.containsKey('username')) {
        changes.add('Username → "${result['username']}"');
      }
      if (result.containsKey('role')) {
        changes.add('Role → ${result['role']}');
      }
      if (result.containsKey('grade')) {
        changes.add('Grade → ${result['grade']}');
      }
      if (result.containsKey('new_mpin')) {
        changes.add('MPIN reset');
      }
      if (result.containsKey('parent_username')) {
        if (result['parent_username'].toString().isEmpty) {
          changes.add('Parent unlinked');
        } else if (result.containsKey('parent_mpin')) {
          changes.add('Parent created & linked → "${result['parent_username']}"');
        } else {
          changes.add('Parent linked → "${result['parent_username']}"');
        }
      }
      if (result.containsKey('_rename_parent_to')) {
        changes.add('Parent username → "${result['_rename_parent_to']}"');
      }
      if (result.containsKey('student_username')) {
        changes.add(result['student_username'].toString().isEmpty
            ? 'Student unlinked'
            : 'Student → "${result['student_username']}"');
      }
      if (result.containsKey('phone')) {
        changes.add(result['phone'].toString().isEmpty
            ? 'Phone removed'
            : 'Phone → "${result['phone']}"');
      }
      if (result.containsKey('email')) {
        changes.add(result['email'].toString().isEmpty
            ? 'Email removed'
            : 'Email → "${result['email']}"');
      }
      if (result.containsKey('teachable_subjects')) {
        final subjects = (result['teachable_subjects'] as List).cast<String>();
        changes.add(subjects.isEmpty
            ? 'Subjects cleared'
            : 'Subjects → ${subjects.join(', ')}');
      }
      if (result.containsKey('additional_subjects')) {
        final subjects = (result['additional_subjects'] as List).cast<String>();
        changes.add(subjects.isEmpty
            ? 'Optional subjects cleared'
            : 'Optional subjects → ${subjects.join(', ')}');
      }

      final summary = changes.isEmpty
          ? 'No changes made.'
          : changes.join('  ·  ');

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('${widget.user.username} updated',
                  style: const TextStyle(
                      fontWeight: FontWeight.bold, fontSize: 14)),
              Text(summary,
                  style: const TextStyle(fontSize: 12)),
              if (result.containsKey('username') || result.containsKey('_rename_parent_to'))
                const Padding(
                  padding: EdgeInsets.only(top: 4),
                  child: Text(
                    'Affected user(s) will be prompted to log in again.',
                    style: TextStyle(fontSize: 11, color: Colors.white70),
                  ),
                ),
            ],
          ),
          backgroundColor: AppColors.success,
          duration: const Duration(seconds: 4),
        ),
      );
    }
  }

  /// The warning is a courtesy: if the count can't be fetched, carry on.
  Future<int> _upcomingClasses() async {
    try {
      return await ref.read(apiClientProvider).upcomingClassCount(widget.user.id);
    } catch (_) {
      return 0;
    }
  }

  /// What this student has paid and owes this year. A courtesy too.
  Future<String?> _feesWarning() async {
    try {
      final year = await ref.read(currentAcademicYearProvider.future);
      final label = year?['year_label'] as String?;
      if (label == null) return null;
      final all = await ref.read(apiClientProvider).getFeeSummaries(label);
      for (final s in all) {
        if (s['student_id'] == widget.user.id) {
          return removedStudentFeesWarning(widget.user.username,
              paid: s['total_paid'] as num? ?? 0,
              due: s['balance_due'] as num? ?? 0);
        }
      }
    } catch (_) {}
    return null;
  }

  bool _revoking = false;

  Future<void> _confirmRevoke() async {
    if (_revoking) return;
    _revoking = true;
    try {
      await _askAndRevoke();
    } finally {
      _revoking = false;
    }
  }

  Future<void> _askAndRevoke() async {
    final warning = switch (widget.user.role) {
      'teacher' =>
        upcomingClassesWarning(widget.user.username, await _upcomingClasses()),
      'student' => await _feesWarning(),
      _ => null,
    };
    if (!mounted) return;
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Revoke Access'),
        content: Text(
            'Permanently remove "${widget.user.username}"? They won\'t be able to '
            'sign in again, and this can\'t be undone. To stop access for a '
            'while, use the switch instead.'
            '${warning == null ? '' : '\n\n$warning'}'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel')),
          ElevatedButton(
            style:
                ElevatedButton.styleFrom(backgroundColor: AppColors.error),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Revoke'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    // Both outlive this row, which goes once the list reloads.
    final container = ProviderScope.containerOf(context, listen: false);
    final messenger = ScaffoldMessenger.of(context);
    String message;
    try {
      await ref.read(apiClientProvider).revokeUser(widget.user.id);
      message = '${widget.user.username} removed.';
    } catch (e) {
      message = "Couldn't remove ${widget.user.username}: ${apiErrorMessage(e)}";
    }
    _usersChanged(container);
    messenger.showSnackBar(SnackBar(
      content: Text(message),
      backgroundColor: AppColors.error,
    ));
  }

  @override
  Widget build(BuildContext context) {
    final roleColor = _roleColor(widget.user.role);
    final isAdmin = widget.user.role == 'admin';

    // Build subtitle info lines
    final infoLines = <String>[];
    if (widget.user.grade != null) infoLines.add('Grade ${widget.user.grade}');
    if (widget.user.role == 'student') {
      infoLines.add(widget.user.parentUsername != null
          ? 'Parent: ${widget.user.parentUsername}'
          : 'No parent linked');
    }
    if (widget.user.role == 'parent') {
      final kids = widget.user.studentUsernames;
      infoLines.add(kids.isEmpty
          ? 'No student linked'
          : '${kids.length > 1 ? 'Students' : 'Student'}: ${kids.join(', ')}');
    }

    return Container(
      decoration: mindForgeCardDecoration(
        color: _isActive ? null : AppColors.error.withValues(alpha: 0.04),
      ),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          // ── Avatar ──────────────────────────────────────────────────
          CircleAvatar(
            radius: 22,
            backgroundColor:
                roleColor.withValues(alpha: _isActive ? 0.15 : 0.07),
            child: Text(
              widget.user.username[0].toUpperCase(),
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.bold,
                color: roleColor.withValues(alpha: _isActive ? 1.0 : 0.4),
              ),
            ),
          ),
          const SizedBox(width: 12),

          // ── Name + info ─────────────────────────────────────────────
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  widget.user.username,
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    fontSize: 14,
                    color: _isActive ? AppColors.textPrimary : AppColors.textMuted,
                  ),
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 3),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                  decoration: BoxDecoration(
                    color: roleColor.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Text(
                    widget.user.role.toUpperCase(),
                    style: TextStyle(
                      fontSize: 10,
                      fontWeight: FontWeight.bold,
                      color: _isActive ? roleColor : AppColors.textMuted,
                    ),
                  ),
                ),
                if (infoLines.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  ...infoLines.map((line) => Text(
                        line,
                        style: const TextStyle(
                            fontSize: 11, color: AppColors.textMuted),
                        overflow: TextOverflow.ellipsis,
                      )),
                ],
              ],
            ),
          ),

          // ── Actions ─────────────────────────────────────────────────
          if (isAdmin)
                  Padding(
              padding: const EdgeInsets.symmetric(horizontal: 8),
              child: Icon(Icons.shield, color: AppColors.primaryDark, size: 22),
            )
          else
            Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                // Active toggle
                if (_toggling)
                  const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                else
                  Transform.scale(
                    scale: 0.85,
                    child: Switch.adaptive(
                      value: _isActive,
                      activeThumbColor: AppColors.success,
                      inactiveTrackColor:
                          AppColors.error.withValues(alpha: 0.3),
                      onChanged: _toggling ? null : _toggleActive,
                    ),
                  ),
                const SizedBox(height: 4),
                // Edit + Revoke buttons
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    _ActionBtn(
                      icon: Icons.edit_outlined,
                      color: AppColors.primary,
                      tooltip: 'Edit',
                      onTap: _toggling ? null : _openEditSheet,
                    ),
                    const SizedBox(width: 4),
                    _ActionBtn(
                      icon: Icons.block,
                      color: AppColors.error,
                      tooltip: 'Revoke',
                      onTap: _toggling ? null : _confirmRevoke,
                    ),
                  ],
                ),
              ],
            ),
        ],
      ),
    );
  }
}

class _ActionBtn extends StatelessWidget {
  final IconData icon;
  final Color color;
  final String tooltip;
  final VoidCallback? onTap;

  const _ActionBtn({
    required this.icon,
    required this.color,
    required this.tooltip,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: tooltip,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(8),
        child: Container(
          padding: const EdgeInsets.all(6),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.10),
            borderRadius: BorderRadius.circular(8),
          ),
          child: Icon(icon, color: onTap == null ? AppColors.textMuted : color, size: 18),
        ),
      ),
    );
  }
}
