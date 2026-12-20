import 'dart:math';

import 'package:dio/dio.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:intl/intl.dart';

import '../../../core/utils/fee_totals.dart';
import '../../../core/providers/school_grades_provider.dart';
import '../../../core/api/api_client.dart';
import '../../../core/models/fees.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/confirm_dialog.dart';
import '../../../core/utils/constants.dart';
import '../../../core/utils/currency.dart';
import '../../../core/utils/image_pick.dart';
import '../providers/admin_provider.dart';
import '../widgets/admin_scaffold.dart';
import '../../../core/widgets/school_logo.dart';
import '../../../core/security/screen_security.dart';
import '../../../core/utils/api_error.dart';
import '../../../core/utils/decimal_input.dart';
import '../../../core/utils/menu_value.dart';
import '../../../core/utils/unsaved_guard.dart';
import '../../../core/utils/year_options.dart';
import 'package:mindforge/core/utils/text_limit.dart';

class AdminFeesScreen extends ConsumerStatefulWidget {
  /// Tab to open on first build: 0 = Fee Structures, 1 = Payments,
  /// 2 = Payment Info. The setup workflow deep-links to tab 2 (bank details).
  final int initialTab;
  const AdminFeesScreen({super.key, this.initialTab = 0});

  @override
  ConsumerState<AdminFeesScreen> createState() => _AdminFeesScreenState();
}

class _AdminFeesScreenState extends ConsumerState<AdminFeesScreen>
    with SingleTickerProviderStateMixin, SecureScreenMixin {
  late final TabController _tabController;
  String _selectedYear = schoolYearLabel();

  @override
  void initState() {
    super.initState();
    _tabController = TabController(
      length: 3,
      vsync: this,
      initialIndex: widget.initialTab.clamp(0, 2),
    );
    WidgetsBinding.instance.addPostFrameCallback((_) => _initYear());
  }

  Future<void> _initYear() async {
    try {
      final data = await ref.read(currentAcademicYearProvider.future);
      final year = data?['year_label'] as String?;
      if (year != null && mounted) setState(() => _selectedYear = year);
    } catch (_) {}
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final years = yearMenuOptions(
        (ref.watch(academicYearsProvider).valueOrNull ?? const [])
            .map((y) => y['year_label'] as String? ?? ''),
        _selectedYear);
    return AdminScaffold(
      showMobileBottomNav: false,
      appBar: AppBar(
        title: const Text('Fee Management'),
        actions: [
          // Year selector
          Padding(
            padding: const EdgeInsets.only(right: 8),
            child: DropdownButton<String>(
              value: _selectedYear,
              dropdownColor: Colors.white,
              // The items are dark for the white menu; the chosen year is
              // drawn separately, in white, on the app bar's dark ground.
              selectedItemBuilder: (_) => years
                  .map((y) => Align(
                        alignment: Alignment.centerLeft,
                        child: Text(y,
                            style: const TextStyle(
                                color: Colors.white,
                                fontSize: 14,
                                fontWeight: FontWeight.w700)),
                      ))
                  .toList(),
              underline: const SizedBox.shrink(),
              icon: const Icon(Icons.arrow_drop_down, color: Colors.white),
              items: years.map((y) => DropdownMenuItem(
                value: y,
                child: Text(y, style: const TextStyle(color: AppColors.textPrimary, fontSize: 14)),
              )).toList(),
              onChanged: (v) {
                if (v != null) setState(() => _selectedYear = v);
              },
            ),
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
            Tab(text: 'Fee Structures'),
            Tab(text: 'Payments'),
            Tab(text: 'Payment Info'),
          ],
        ),
      ),
      body: SafeArea(
        top: false,
        bottom: true,
        child: TabBarView(
          controller: _tabController,
          children: [
            _NeedsAcademicYear(
                child: _FeeStructuresTab(selectedYear: _selectedYear)),
            _NeedsAcademicYear(child: _PaymentsTab(selectedYear: _selectedYear)),
            const _PaymentInfoTab(),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Tab 1: Fee Structures
// ─────────────────────────────────────────────────────────────────────────────

class _FeeStructuresTab extends ConsumerStatefulWidget {
  final String selectedYear;
  const _FeeStructuresTab({required this.selectedYear});

  @override
  ConsumerState<_FeeStructuresTab> createState() => _FeeStructuresTabState();
}

class _FeeStructuresTabState extends ConsumerState<_FeeStructuresTab> {
  bool _showAddForm = false;
  int? _newGradeChoice; // null: the first grade that needs one

  /// Grades with no fee structure in the selected year. The form offered
  /// every grade and started on the first, so it could start on one that
  /// already had a structure: the admin confirmed "Is this correct?" and
  /// then got "already exists".
  List<int> get _openGrades => gradesWithoutFee(
      ref.read(schoolGradesProvider),
      ref.read(feeStructuresProvider(widget.selectedYear)).valueOrNull ??
          const []);
  int get _newGrade {
    final open = _openGrades;
    return startingGrade(
        open.isEmpty ? ref.read(schoolGradesProvider) : open, _newGradeChoice);
  }
  // Empty, with a grey "0" hint: they started as the text "0", so typing
  // 25000 into one read "025000". An empty field counts as ₹0.
  final _baseCtrl = TextEditingController();
  final _econCtrl = TextEditingController();
  final _compCtrl = TextEditingController();
  final _aiCtrl = TextEditingController();

  @override
  void dispose() {
    _baseCtrl.dispose();
    _econCtrl.dispose();
    _compCtrl.dispose();
    _aiCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final structuresAsync = ref.watch(feeStructuresProvider(widget.selectedYear));
    ref.watch(schoolGradesProvider);
    final allHaveFees =
        structuresAsync.hasValue && _openGrades.isEmpty;

    return RefreshIndicator(
      onRefresh: () async =>
          ref.invalidate(feeStructuresProvider(widget.selectedYear)),
      child: SingleChildScrollView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ElevatedButton.icon(
            icon: Icon(_showAddForm && !allHaveFees ? Icons.close : Icons.add),
            label: Text(_showAddForm && !allHaveFees
                ? 'Cancel'
                : 'Add Fee Structure'),
            onPressed: allHaveFees
                ? null
                : () => setState(() => _showAddForm = !_showAddForm),
          ),
          if (allHaveFees) ...[
            const SizedBox(height: 8),
            Text(
              'Every grade has a fee structure for ${widget.selectedYear}. '
              'Edit one below to change it.',
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.textMuted),
            ),
          ],
          if (_showAddForm && !allHaveFees) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: mindForgeCardDecoration(
                  color: AppColors.primary.withValues(alpha: 0.04)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  DropdownButtonFormField<int>(
                    key: ValueKey(_newGrade),
                    initialValue: _newGrade,
                    decoration: const InputDecoration(labelText: 'Grade'),
                    items: pickableGrades(_openGrades, keep: _newGrade)
                        .map((g) => DropdownMenuItem(
                            value: g, child: Text('Grade $g')))
                        .toList(),
                    onChanged: (v) {
                      if (v != null) setState(() => _newGradeChoice = v);
                    },
                  ),
                  const SizedBox(height: 8),
                  _FeeField(ctrl: _baseCtrl, label: 'Base Amount'),
                  _FeeField(ctrl: _econCtrl, label: 'Economics Fee'),
                  _FeeField(ctrl: _compCtrl, label: 'Computer Fee'),
                  _FeeField(ctrl: _aiCtrl, label: 'AI Fee'),
                  const SizedBox(height: 12),
                  ElevatedButton(
                      onPressed: _createStructure,
                      child: const Text('Save')),
                ],
              ),
            ),
          ],
          const SizedBox(height: 16),
          structuresAsync.when(
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (e, _) => ErrorView(
              error: e,
              onRetry: () => ref.invalidate(feeStructuresProvider),
            ),
            data: (structures) {
              if (structures.isEmpty) {
                return const Center(child: Text('No fee structures yet.'));
              }
              return Column(
                children: structures
                    .map((s) => _FeeStructureTile(key: ValueKey(s.id), structure: s))
                    .toList(),
              );
            },
          ),
        ],
      ),
      ),
    );
  }

  Future<void> _createStructure() async {
    final base = double.tryParse(_baseCtrl.text) ?? 0;
    final econ = double.tryParse(_econCtrl.text) ?? 0;
    final comp = double.tryParse(_compCtrl.text) ?? 0;
    final ai = double.tryParse(_aiCtrl.text) ?? 0;
    final ok = await showConfirmDialog(
      context,
      title: 'Confirm fee structure',
      message: 'Grade $_newGrade · ${widget.selectedYear}\n'
          'Base fee: ${formatInr(base)}\n'
          'Economics: ${formatInr(econ)}   '
          'Computer: ${formatInr(comp)}   '
          'AI: ${formatInr(ai)}\n\n'
          'Is this correct?',
      confirmLabel: 'Save',
    );
    if (!ok || !mounted) return;
    try {
      final api = ref.read(apiClientProvider);
      await api.createFeeStructure({
        'academic_year': widget.selectedYear,
        'grade': _newGrade,
        'base_amount': base,
        'economics_fee': econ,
        'computer_fee': comp,
        'ai_fee': ai,
      });
      ref.invalidate(feeStructuresProvider);
      ref.invalidate(feeSummariesProvider);
      ref.invalidate(adminSetupStatusProvider);
      for (final c in [_baseCtrl, _econCtrl, _compCtrl, _aiCtrl]) {
        c.clear();
      }
      setState(() => _showAddForm = false);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Fee structure saved!'),
            backgroundColor: AppColors.success));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error));
      }
    }
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Tab 2: Payments Received
// ─────────────────────────────────────────────────────────────────────────────

class _PaymentsTab extends ConsumerStatefulWidget {
  final String selectedYear;
  const _PaymentsTab({required this.selectedYear});

  @override
  ConsumerState<_PaymentsTab> createState() => _PaymentsTabState();
}

class _PaymentsTabState extends ConsumerState<_PaymentsTab> {
  int? _filterGrade;
  int? _filterStudentId;

  @override
  Widget build(BuildContext context) {
    final summariesAsync = ref.watch(feeSummariesProvider(widget.selectedYear));

    return summariesAsync.when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => ErrorView(
        error: e,
        onRetry: () => ref.invalidate(feeSummariesProvider),
      ),
      data: (summaries) {
        if (summaries.isEmpty) {
          return RefreshIndicator(
            onRefresh: () async =>
                ref.invalidate(feeSummariesProvider(widget.selectedYear)),
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              children: const [
                Padding(
                  padding: EdgeInsets.only(top: 80),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    Icon(Icons.people_outline,
                        size: 56, color: AppColors.textMuted),
                    SizedBox(height: 12),
                    Text('No approved students yet.',
                        style: TextStyle(color: AppColors.textSecondary)),
                  ]),
                ),
              ],
            ),
          );
        }

        // Build filtered list
        final gradeFiltered = _filterGrade == null
            ? List<dynamic>.from(summaries)
            : summaries
                .where((s) => (s['grade'] as int) == _filterGrade)
                .toList();

        // A student removed elsewhere drops out of the refreshed list; their
        // id is then no longer a menu item (which throws), so it's cleared.
        final studentId = presentOrNull(_filterStudentId,
            gradeFiltered.map((s) => s['student_id'] as int));
        if (studentId != _filterStudentId) {
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (mounted) setState(() => _filterStudentId = studentId);
          });
        }

        final displayed = studentId == null
            ? gradeFiltered
            : gradeFiltered
                .where((s) => (s['student_id'] as int) == studentId)
                .toList();

        // Totals across displayed students. Balance adds up each student's
        // own balance due (never below ₹0), as the pending-fees report does.
        // It was total fee minus total paid, so one overpaid student, or a
        // payment recorded before the grade had a fee, cancelled out what
        // everyone else owed: Sunrise showed a balance of −₹75,11,999.50
        // with ₹25,00,000 outstanding.
        final totals = feeTotals(displayed.cast<Map<String, dynamic>>());
        final totalFeeAll = totals.fee;
        final totalPaidAll = totals.paid;
        final balanceAll = totals.due;

        return RefreshIndicator(
          onRefresh: () async =>
              ref.invalidate(feeSummariesProvider(widget.selectedYear)),
          child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          children: [
            // ── Grade + Student filter dropdowns ──────────────────────────
            Container(
              padding: const EdgeInsets.all(12),
              decoration: mindForgeCardDecoration(
                  color: AppColors.primary.withValues(alpha: 0.04)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  DropdownButtonFormField<int?>(
                    initialValue: _filterGrade,
                    decoration: const InputDecoration(
                      labelText: 'Filter by Grade',
                      prefixIcon: Icon(Icons.school_outlined),
                      isDense: true,
                    ),
                    items: [
                      const DropdownMenuItem(
                          value: null, child: Text('All Grades')),
                      ...pickableGrades(ref.watch(schoolGradesProvider), keep: _filterGrade).map((g) => DropdownMenuItem(
                            value: g,
                            child: Text('Grade $g'),
                          )),
                    ],
                    onChanged: (v) => setState(() {
                      _filterGrade = v;
                      _filterStudentId = null; // reset student when grade changes
                    }),
                  ),
                  const SizedBox(height: 10),
                  DropdownButtonFormField<int?>(
                    // A long name or subject overflowed the field on a phone (2026-12-17).
                    isExpanded: true,
                    key: ValueKey('student-$studentId'),
                    initialValue: studentId,
                    decoration: const InputDecoration(
                      labelText: 'Select Student',
                      prefixIcon: Icon(Icons.person_outline),
                      isDense: true,
                    ),
                    items: [
                      const DropdownMenuItem(
                          value: null, child: Text('All Students')),
                      ...gradeFiltered.map((s) => DropdownMenuItem(
                            value: s['student_id'] as int,
                            child: Text(
                                '${s['username']}  •  Grade ${s['grade']}'),
                          )),
                    ],
                    onChanged: (v) =>
                        setState(() => _filterStudentId = v),
                  ),
                ],
              ),
            ),

            const SizedBox(height: 16),

            // Summary banner
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                gradient:       LinearGradient(
                  colors: [AppColors.primaryDark, AppColors.primary],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
                borderRadius: BorderRadius.circular(16),
              ),
              child: Row(
                children: [
                  _SummaryChip('Total Due', formatInr(totalFeeAll),
                      Colors.white70, Colors.white),
                  _SummaryChip('Collected', formatInr(totalPaidAll),
                      Colors.greenAccent.shade100, Colors.greenAccent),
                  _SummaryChip('Balance', formatInr(balanceAll),
                      Colors.orange.shade100, Colors.orangeAccent),
                ],
              ),
            ),

            const SizedBox(height: 16),

            if (displayed.isEmpty)
              const Center(
                child: Padding(
                  padding: EdgeInsets.only(top: 24),
                  child: Text('No students match the selected filters.',
                      style: TextStyle(color: AppColors.textSecondary)),
                ),
              ),

            // Per-student cards. Keyed, or an amount typed for one student
            // moves to another when the filter changes.
            ...displayed.map((s) => _StudentPaymentCard(
                  key: ValueKey((s['student_id'], widget.selectedYear)),
                  summary: s,
                  academicYear: widget.selectedYear,
                  onPaymentRecorded: () {
                    ref.invalidate(feeSummariesProvider);
                  },
                )),
          ],
          ),
        );
      },
    );
  }
}

class _SummaryChip extends StatelessWidget {
  final String label;
  final String value;
  final Color labelColor;
  final Color valueColor;
  const _SummaryChip(this.label, this.value, this.labelColor, this.valueColor);

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Column(
        children: [
          Text(label,
              style: TextStyle(fontSize: 10, color: labelColor),
              textAlign: TextAlign.center),
          const SizedBox(height: 4),
          Text(value,
              style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.bold,
                  color: valueColor),
              textAlign: TextAlign.center),
        ],
      ),
    );
  }
}

class _StudentPaymentCard extends ConsumerStatefulWidget {
  final Map<String, dynamic> summary;
  final String academicYear;
  final VoidCallback onPaymentRecorded;

  const _StudentPaymentCard({
    super.key,
    required this.summary,
    required this.academicYear,
    required this.onPaymentRecorded,
  });

  @override
  ConsumerState<_StudentPaymentCard> createState() =>
      _StudentPaymentCardState();
}

class _StudentPaymentCardState extends ConsumerState<_StudentPaymentCard> {
  bool _expanded = false;
  final _amountCtrl = TextEditingController();
  final _notesCtrl = TextEditingController();
  bool _recording = false;
  DateTime _selectedDate = DateTime.now();

  // A stable idempotency key for the payment currently being entered. Held
  // across a failed attempt and the retry interceptor's re-POSTs so the same
  // payment can't be recorded twice; rotated only once a payment succeeds.
  String? _paymentKey;

  @override
  void dispose() {
    _amountCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _selectedDate,
      firstDate: DateTime(2020),
      lastDate: DateTime.now(),
    );
    if (picked != null) setState(() => _selectedDate = picked);
  }

  // A grade with no fee structure has a ₹0 total, so its ₹0 balance isn't
  // "paid" — it's unset. Showing "PAID · Fully paid" hid that the admin still
  // has to set the grade's fees (#24).
  bool get _noFeeSet => (widget.summary['total_fee'] as num) <= 0;

  // Paid beyond the fee, e.g. after an optional subject was removed. It
  // showed as "PAID · Fully paid", hiding money the school owes back.
  double get _refund =>
      (widget.summary['refund_due'] as num? ?? 0).toDouble();

  Color get _statusColor {
    final balance = (widget.summary['balance_due'] as num).toDouble();
    if (_noFeeSet) return AppColors.textSecondary;
    if (_refund > 0) return AppColors.warning;
    if (balance <= 0) return AppColors.success;
    final paid = (widget.summary['total_paid'] as num).toDouble();
    final total = (widget.summary['total_fee'] as num).toDouble();
    if (total > 0 && paid / total >= 0.5) return AppColors.warning;
    return AppColors.error;
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.summary;
    final username = s['username'] as String;
    final grade = s['grade'] as int;
    final totalFee = (s['total_fee'] as num).toDouble();
    final totalPaid = (s['total_paid'] as num).toDouble();
    final balance = (s['balance_due'] as num).toDouble();
    final payments = s['payments'] as List<dynamic>;
    final paidFraction = totalFee > 0 ? (totalPaid / totalFee).clamp(0.0, 1.0) : 0.0;

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      decoration: mindForgeCardDecoration(),
      child: Column(
        children: [
          // Header row
          InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: () => setState(() => _expanded = !_expanded),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                children: [
                  Row(
                    children: [
                      CircleAvatar(
                        radius: 20,
                        backgroundColor:
                            _statusColor.withValues(alpha: 0.15),
                        child: Text(
                          username[0].toUpperCase(),
                          style: TextStyle(
                              color: _statusColor,
                              fontWeight: FontWeight.bold),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(username,
                                style: const TextStyle(
                                    fontWeight: FontWeight.bold,
                                    fontSize: 15)),
                            Text('Grade $grade',
                                style: const TextStyle(
                                    fontSize: 12,
                                    color: AppColors.textSecondary)),
                          ],
                        ),
                      ),
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Text(
                            _noFeeSet
                                ? 'NO FEE'
                                : _refund > 0
                                    ? formatInr(_refund)
                                    : balance <= 0
                                        ? 'PAID'
                                        : formatInr(balance),
                            style: TextStyle(
                                fontWeight: FontWeight.bold,
                                color: _statusColor,
                                fontSize: 14),
                          ),
                          Text(
                            _noFeeSet
                                ? 'No fee set'
                                : _refund > 0
                                    ? 'Refund due'
                                    : balance <= 0
                                        ? 'Fully paid'
                                        : 'Balance due',
                            style: const TextStyle(
                                fontSize: 10,
                                color: AppColors.textSecondary),
                          ),
                        ],
                      ),
                      const SizedBox(width: 8),
                      Icon(
                          _expanded
                              ? Icons.expand_less
                              : Icons.expand_more,
                          color: AppColors.textSecondary),
                    ],
                  ),
                  const SizedBox(height: 10),
                  // Progress bar
                  ClipRRect(
                    borderRadius: BorderRadius.circular(4),
                    child: LinearProgressIndicator(
                      value: paidFraction,
                      minHeight: 6,
                      backgroundColor: Colors.grey.shade200,
                      valueColor:
                          AlwaysStoppedAnimation<Color>(_statusColor),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                          'Paid: ${formatInr(totalPaid)}',
                          style: const TextStyle(
                              fontSize: 11,
                              color: AppColors.textSecondary)),
                      Text(
                          'Total: ${formatInr(totalFee)}',
                          style: const TextStyle(
                              fontSize: 11,
                              color: AppColors.textSecondary)),
                    ],
                  ),
                ],
              ),
            ),
          ),

          // Expanded: payment log + record payment
          if (_expanded) ...[
            const Divider(height: 1),
            Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Payment log
                  if (payments.isNotEmpty) ...[
                    const Text('Payment History',
                        style: TextStyle(
                            fontWeight: FontWeight.w600, fontSize: 13)),
                    const SizedBox(height: 8),
                    // Keyed: a new payment goes on top, and its row used to
                    // keep the text of the one it pushed down, so Edit, Save
                    // would have overwritten it (2026-12-19).
                    ...payments.map((p) => _PaymentLogTile(
                          key: ValueKey(p['id']),
                          payment: p,
                          onChanged: widget.onPaymentRecorded,
                        )),
                    const Divider(),
                    const SizedBox(height: 4),
                  ],

                  // Record new payment
                  const Text('Record Payment',
                      style: TextStyle(
                          fontWeight: FontWeight.w600, fontSize: 13)),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _amountCtrl,
                          decoration: const InputDecoration(
                            labelText: 'Amount (₹)',
                            prefixIcon: Icon(Icons.currency_rupee),
                            isDense: true,
                          ),
                          keyboardType: const TextInputType.numberWithOptions(
                              decimal: true),
                          inputFormatters: [DecimalInputFormatter.money()],
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextField(
                          controller: _notesCtrl,
                          decoration: const InputDecoration(
                            labelText: 'Notes (optional)',
                            prefixIcon: Icon(Icons.note_outlined),
                            isDense: true,
                          ),
                          inputFormatters: const [
                            CodePointLimit(1000)
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  InkWell(
                    onTap: _pickDate,
                    borderRadius: BorderRadius.circular(8),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      decoration: BoxDecoration(
                        border: Border.all(color: AppColors.divider),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.calendar_today_outlined, size: 16, color: AppColors.textSecondary),
                          const SizedBox(width: 8),
                          Text(
                            'Payment Date: ${DateFormat('d MMM yyyy').format(_selectedDate)}',
                            style: const TextStyle(fontSize: 13, color: AppColors.textSecondary),
                          ),
                          const Spacer(),
                          const Icon(Icons.edit_outlined, size: 14, color: AppColors.textMuted),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  SizedBox(
                    height: 40,
                    child: ElevatedButton.icon(
                      icon: _recording
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(
                                  strokeWidth: 2, color: Colors.white))
                          : const Icon(Icons.add, size: 18),
                      label: Text(_recording
                          ? 'Saving...'
                          : 'Record Payment'),
                      style: ElevatedButton.styleFrom(
                          backgroundColor: AppColors.success),
                      onPressed: _recording ? null : _recordPayment,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  Future<void> _recordPayment() async {
    if (_recording) return;
    final amount = double.tryParse(_amountCtrl.text.trim());
    if (amount == null || amount <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Enter a valid amount.'),
          backgroundColor: AppColors.error));
      return;
    }
    setState(() => _recording = true);
    // Reuse the pending key if this is a retry of the same payment; mint a new
    // one for a fresh payment. '${micros}-${rand}' is a unique opaque token —
    // the backend treats it as a string, so it needs no uuid package.
    // (Not `1 << 32`: that is 0 in a browser, and nextInt(0) throws, so no
    // payment could be recorded on the web, 2026-12-19.)
    final key = _paymentKey ??=
        '${DateTime.now().microsecondsSinceEpoch}-${Random().nextInt(0x7fffffff)}';
    try {
      final api = ref.read(apiClientProvider);
      await api.recordFeePayment(
        {
          'student_id': widget.summary['student_id'] as int,
          'amount': amount,
          'notes': _notesCtrl.text.trim().isEmpty
              ? null
              : _notesCtrl.text.trim(),
          'paid_at': _selectedDate.toIso8601String(),
        },
        idempotencyKey: key,
      );
      _onPaymentDone(
          '${formatInr(amount)} recorded for ${widget.summary['username']}');
    } on DioException catch (e) {
      // A 409 on our idempotency key means this exact payment already landed
      // (a lost response or a double-submit) — not an error to alarm the admin
      // with. Refresh so they see the payment that did go through.
      if (e.response?.statusCode == 409) {
        _onPaymentDone('That payment was already recorded.');
      } else if (mounted) {
        setState(() => _recording = false);
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error));
      }
    } catch (e) {
      if (mounted) {
        setState(() => _recording = false);
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error));
      }
    }
  }

  /// Shared success path for a recorded (or already-recorded) payment: clear
  /// the form, rotate the idempotency key so the next payment is distinct, and
  /// refresh the list.
  void _onPaymentDone(String message) {
    _amountCtrl.clear();
    _notesCtrl.clear();
    if (mounted) {
      setState(() {
        _selectedDate = DateTime.now();
        _paymentKey = null;
        _recording = false;
      });
    } else {
      _paymentKey = null;
    }
    widget.onPaymentRecorded();
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(message), backgroundColor: AppColors.success));
    }
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Tab 3: Payment Info
// ─────────────────────────────────────────────────────────────────────────────

class _PaymentInfoTab extends ConsumerStatefulWidget {
  const _PaymentInfoTab();

  @override
  ConsumerState<_PaymentInfoTab> createState() => _PaymentInfoTabState();
}

class _PaymentInfoTabState extends ConsumerState<_PaymentInfoTab>
    with AutomaticKeepAliveClientMixin, UnsavedChangesGuard {
  // Options with typing that isn't saved. Looking at the Payments tab used to
  // throw away a half-typed account without a word (QA 2026-12-19).
  final Set<int> _unsaved = {};

  @override
  bool get wantKeepAlive => _unsaved.isNotEmpty;

  @override
  bool get hasUnsavedChanges => _unsaved.isNotEmpty;

  @override
  String get unsavedMessage =>
      "The payment details you typed haven't been saved yet.";

  void _onUnsaved(int slot, bool unsaved) {
    if (_unsaved.contains(slot) == unsaved) return;
    setState(() => unsaved ? _unsaved.add(slot) : _unsaved.remove(slot));
    updateKeepAlive();
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final infoAsync = ref.watch(paymentInfoProvider);
    return guardUnsaved(infoAsync.when(
      // A failed refresh keeps the forms, and what's typed in them.
      skipError: true,
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => ErrorView(
        error: e,
        onRetry: () => ref.invalidate(paymentInfoProvider),
      ),
      data: (options) {
        // Build a map slot→info for quick lookup
        final bySlot = {for (final o in options) o.slot: o};
        return RefreshIndicator(
          onRefresh: () async => ref.invalidate(paymentInfoProvider),
          // Not a ListView: that drops a card scrolled out of view, and the
          // typing in it.
          child: SingleChildScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Payment Options',
                style: Theme.of(context).textTheme.headlineSmall),
            const SizedBox(height: 4),
            const Text(
              'Set up to 3 payment options shown to parents.',
              style: TextStyle(fontSize: 12, color: AppColors.textSecondary),
            ),
            const SizedBox(height: 16),
            for (int slot = 1; slot <= 3; slot++) ...[
              _PaymentSlotCard(
                  key: ValueKey('slot_$slot'),
                  slot: slot,
                  existing: bySlot[slot],
                  onUnsaved: (v) => _onUnsaved(slot, v)),
              const SizedBox(height: 16),
            ],
          ],
          ),
          ),
        );
      },
    ));
  }
}

class _PaymentSlotCard extends ConsumerStatefulWidget {
  final int slot;
  final PaymentInfoModel? existing;
  final ValueChanged<bool> onUnsaved;
  const _PaymentSlotCard(
      {super.key, required this.slot, this.existing, required this.onUnsaved});

  @override
  ConsumerState<_PaymentSlotCard> createState() => _PaymentSlotCardState();
}

class _PaymentSlotCardState extends ConsumerState<_PaymentSlotCard> {
  final _labelCtrl = TextEditingController();
  final _bankNameCtrl = TextEditingController();
  final _branchCtrl = TextEditingController();
  final _holderCtrl = TextEditingController();
  final _accountCtrl = TextEditingController();
  final _ifscCtrl = TextEditingController();
  final _upiCtrl = TextEditingController();
  late final _ctrls = [
    _labelCtrl, _bankNameCtrl, _branchCtrl, _holderCtrl, _accountCtrl,
    _ifscCtrl, _upiCtrl,
  ];
  // The form as loaded or last saved.
  List<String> _savedText = const [];
  bool _expanded = false;
  bool _saving = false;
  bool _uploadingQr = false;
  String? _qrUrl;

  @override
  void initState() {
    super.initState();
    _fill(widget.existing);
    _expanded = widget.existing != null;
    for (final c in _ctrls) {
      c.addListener(_onEdit);
    }
  }

  bool get _unsaved {
    for (var i = 0; i < _ctrls.length; i++) {
      if (_ctrls[i].text.trim() != _savedText[i].trim()) return true;
    }
    return false;
  }

  void _onEdit() => widget.onUnsaved(_unsaved);

  /// Shows [e] as the server has it (an IFSC in capitals, an account number
  /// without spaces).
  void _fill(PaymentInfoModel? e) {
    _savedText = [
      e?.label ?? 'Option ${widget.slot}',
      e?.bankName ?? '',
      e?.branch ?? '',
      e?.accountHolder ?? '',
      e?.accountNumber ?? '',
      e?.ifsc ?? '',
      e?.upiId ?? '',
    ];
    for (var i = 0; i < _ctrls.length; i++) {
      if (_ctrls[i].text != _savedText[i]) _ctrls[i].text = _savedText[i];
    }
    _qrUrl = e?.qrCodeUrl;
  }

  @override
  void didUpdateWidget(_PaymentSlotCard old) {
    super.didUpdateWidget(old);
    // Saved elsewhere, or refreshed: follow it unless something is being typed.
    // Filling reports to the parent, which can't rebuild during a build.
    if (old.existing?.updatedAt != widget.existing?.updatedAt && !_unsaved) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && !_unsaved) setState(() => _fill(widget.existing));
      });
    }
  }

  @override
  void dispose() {
    for (final c in _ctrls) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    if (_saving) return;
    final acct = _accountCtrl.text.trim();
    final ifsc = _ifscCtrl.text.trim().toUpperCase();
    final upi = _upiCtrl.text.trim();
    final ok = await showConfirmDialog(
      context,
      title: 'Confirm payment details',
      message: 'Bank: ${_bankNameCtrl.text.trim().isEmpty ? '—' : _bankNameCtrl.text.trim()}\n'
          'Account holder: ${_holderCtrl.text.trim().isEmpty ? '—' : _holderCtrl.text.trim()}\n'
          'Account no.: ${acct.isEmpty ? '—' : acct}\n'
          'IFSC: ${ifsc.isEmpty ? '—' : ifsc}\n'
          'UPI: ${upi.isEmpty ? '—' : upi}\n\n'
          'Is this correct?',
      confirmLabel: 'Save',
    );
    if (!ok || !mounted) return;
    setState(() => _saving = true);
    try {
      final api = ref.read(apiClientProvider);
      final saved = await api.updatePaymentInfo(widget.slot, {
        'label': _labelCtrl.text.trim(),
        'bank_name': _bankNameCtrl.text.trim(),
        'branch': _branchCtrl.text.trim(),
        'account_holder': _holderCtrl.text.trim(),
        'account_number': acct,
        'ifsc': ifsc,
        'upi_id': upi,
      });
      if (mounted) {
        setState(() => _fill(PaymentInfoModel.fromJson(saved)));
        _onEdit();
      }
      ref.invalidate(paymentInfoProvider);
      ref.invalidate(adminSetupStatusProvider);
      if (mounted) {
        // Families only see an option they can pay to (the server's rule).
        final payable = acct.isNotEmpty || upi.isNotEmpty || _qrUrl != null;
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(payable
                ? 'Option ${widget.slot} saved!'
                : "Option ${widget.slot} saved, but families won't see it until "
                    'it has an account number, UPI ID or QR code.'),
            backgroundColor: payable ? AppColors.success : AppColors.warning));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _uploadQr() async {
    if (_uploadingQr) return;
    final picker = ImagePicker();
    final picked = await pickImageBytes(picker, imageQuality: 90, maxDimension: 2048);
    if (picked == null || !mounted) return;
    setState(() => _uploadingQr = true);
    try {
      final bytes = picked.bytes;
      final api = ref.read(apiClientProvider);
      final result = await api.uploadQrCode(bytes, picked.name, widget.slot);
      if (mounted) setState(() => _qrUrl = result['qr_code_url'] as String?);
      ref.invalidate(paymentInfoProvider);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('QR uploaded!'), backgroundColor: AppColors.success));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Upload failed: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error));
      }
    } finally {
      if (mounted) setState(() => _uploadingQr = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final hasData = widget.existing != null;
    // Families only see an option they can pay to (the server's rule), so a
    // name with no account, UPI ID or QR isn't "Set".
    final e = widget.existing;
    final payable = e != null &&
        (e.accountNumber != null || e.upiId != null || e.qrCodeUrl != null);
    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      child: Column(
        children: [
          // Header row
          InkWell(
            borderRadius: BorderRadius.circular(14),
            onTap: () => setState(() => _expanded = !_expanded),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
              child: Row(
                children: [
                  CircleAvatar(
                    backgroundColor: hasData
                        ? AppColors.primary.withValues(alpha: 0.15)
                        : Colors.grey.shade200,
                    child: Text('${widget.slot}',
                        style: TextStyle(
                            fontWeight: FontWeight.bold,
                            color: hasData ? AppColors.primary : Colors.grey)),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          _labelCtrl.text.isEmpty
                              ? 'Option ${widget.slot}'
                              : _labelCtrl.text,
                          style: const TextStyle(
                              fontWeight: FontWeight.w600, fontSize: 15),
                        ),
                        if (hasData && widget.existing!.bankName != null)
                          Text(widget.existing!.bankName!,
                              style: const TextStyle(
                                  fontSize: 12,
                                  color: AppColors.textSecondary)),
                      ],
                    ),
                  ),
                  if (hasData)
                    Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                          color: (payable ? AppColors.success : AppColors.warning)
                              .withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(8)),
                      child: Text(payable ? 'Set' : 'Incomplete',
                          style: TextStyle(
                              fontSize: 11,
                              color: payable
                                  ? AppColors.success
                                  : AppColors.warning,
                              fontWeight: FontWeight.w600)),
                    ),
                  const SizedBox(width: 8),
                  Icon(_expanded ? Icons.expand_less : Icons.expand_more,
                      color: AppColors.textSecondary),
                ],
              ),
            ),
          ),
          // Expanded form
          if (_expanded)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
              child: FrozenWhileSaving(
              saving: _saving,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Divider(),
                  const SizedBox(height: 8),
                  TextField(
                      controller: _labelCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Label (e.g. HDFC Bank)',
                          prefixIcon: Icon(Icons.label_outline))),
                  const SizedBox(height: 10),
                  TextField(
                      controller: _bankNameCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Bank Name',
                          prefixIcon: Icon(Icons.account_balance))),
                  const SizedBox(height: 10),
                  TextField(
                      controller: _branchCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Branch',
                          prefixIcon: Icon(Icons.location_city_outlined))),
                  const SizedBox(height: 10),
                  TextField(
                      controller: _holderCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Account Holder',
                          prefixIcon: Icon(Icons.person_outline))),
                  const SizedBox(height: 10),
                  TextField(
                      controller: _accountCtrl,
                      decoration: const InputDecoration(
                          labelText: 'Account Number',
                          prefixIcon: Icon(Icons.credit_card)),
                      keyboardType: TextInputType.number),
                  const SizedBox(height: 10),
                  TextField(
                      controller: _ifscCtrl,
                      decoration: const InputDecoration(
                          labelText: 'IFSC Code',
                          prefixIcon: Icon(Icons.tag)),
                      textCapitalization: TextCapitalization.characters),
                  const SizedBox(height: 10),
                  TextField(
                      controller: _upiCtrl,
                      decoration: const InputDecoration(
                          labelText: 'UPI ID',
                          prefixIcon: Icon(Icons.qr_code))),
                  const SizedBox(height: 16),
                  // QR section
                  Row(
                    children: [
                      Container(
                        width: 100,
                        height: 100,
                        decoration: BoxDecoration(
                          border:
                              Border.all(color: AppColors.divider, width: 2),
                          borderRadius: BorderRadius.circular(10),
                          color: Colors.grey.shade50,
                        ),
                        child: _qrUrl != null
                            ? ClipRRect(
                                borderRadius: BorderRadius.circular(8),
                                child: CachedNetworkImage(
                                    imageUrl: _qrUrl!,
                                    fit: BoxFit.contain,
                                    errorWidget: (_, __, ___) => const Icon(
                                        Icons.broken_image,
                                        color: AppColors.textMuted)))
                            : const Center(
                                child: Icon(Icons.qr_code_2,
                                    size: 40, color: AppColors.textMuted)),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: ElevatedButton.icon(
                          icon: _uploadingQr
                              ? const SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(
                                      strokeWidth: 2, color: Colors.white))
                              : const Icon(Icons.photo_library, size: 18),
                          label: Text(_uploadingQr
                              ? 'Uploading...'
                              : _qrUrl != null
                                  ? 'Change QR'
                                  : 'Upload QR'),
                          style: ElevatedButton.styleFrom(
                              backgroundColor: AppColors.secondary),
                          onPressed: _uploadingQr ? null : _uploadQr,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  SizedBox(
                    height: 46,
                    child: ElevatedButton.icon(
                      icon: _saving
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(
                                  strokeWidth: 2, color: Colors.white))
                          : const Icon(Icons.save),
                      label: Text(_saving ? 'Saving...' : 'Save Option ${widget.slot}'),
                      onPressed: _saving ? null : _save,
                    ),
                  ),
                ],
              ),
              ),
            ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Shared helpers
// ─────────────────────────────────────────────────────────────────────────────

/// A fee's text for editing: empty for ₹0, so the "0" hint shows and typing
/// doesn't land after a leftover 0.
/// The grades still without a fee structure, in the school's order.
List<int> gradesWithoutFee(
        List<int> offered, List<FeeStructureModel> structures) =>
    [
      for (final g in offered)
        if (!structures.any((s) => s.grade == g)) g
    ];

String feeFieldText(num amount) => amount == 0 ? '' : editableAmount(amount);

class _FeeField extends StatelessWidget {
  final TextEditingController ctrl;
  final String label;
  const _FeeField({required this.ctrl, required this.label});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: TextField(
        controller: ctrl,
        decoration:
            InputDecoration(labelText: label, prefixText: '₹ ', hintText: '0'),
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        inputFormatters: [DecimalInputFormatter.money()],
      ),
    );
  }
}

class _FeeStructureTile extends ConsumerStatefulWidget {
  final FeeStructureModel structure;
  const _FeeStructureTile({super.key, required this.structure});

  @override
  ConsumerState<_FeeStructureTile> createState() => _FeeStructureTileState();
}

class _FeeStructureTileState extends ConsumerState<_FeeStructureTile> {
  bool _editing = false;
  bool _saving = false;

  final _baseCtrl = TextEditingController();
  final _econCtrl = TextEditingController();
  final _compCtrl = TextEditingController();
  final _aiCtrl = TextEditingController();

  /// As in the payment rows: always start from the saved amounts.
  void _toggleEditing() {
    _baseCtrl.text = feeFieldText(widget.structure.baseAmount);
    _econCtrl.text = feeFieldText(widget.structure.economicsFee);
    _compCtrl.text = feeFieldText(widget.structure.computerFee);
    _aiCtrl.text = feeFieldText(widget.structure.aiFee);
    setState(() => _editing = !_editing);
  }

  @override
  void dispose() {
    _baseCtrl.dispose();
    _econCtrl.dispose();
    _compCtrl.dispose();
    _aiCtrl.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_saving) return;
    // Blank means 0 for an optional subject, but a cleared base amount would
    // have set the grade's whole fee to 0.
    if (double.tryParse(_baseCtrl.text) == null) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Enter the base amount.'),
          backgroundColor: AppColors.error));
      return;
    }
    setState(() => _saving = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.updateFeeStructure(widget.structure.id, {
        'base_amount': double.tryParse(_baseCtrl.text) ?? 0,
        'economics_fee': double.tryParse(_econCtrl.text) ?? 0,
        'computer_fee': double.tryParse(_compCtrl.text) ?? 0,
        'ai_fee': double.tryParse(_aiCtrl.text) ?? 0,
      });
      ref.invalidate(feeStructuresProvider);
      ref.invalidate(feeSummariesProvider);
      setState(() => _editing = false);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Fee structure updated!'),
            backgroundColor: AppColors.success));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _delete() async {
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Delete Fee Structure'),
        content: Text(
            'Delete fee structure for Grade ${widget.structure.grade}? This cannot be undone.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.error),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      final api = ref.read(apiClientProvider);
      await api.deleteFeeStructure(widget.structure.id);
      ref.invalidate(feeStructuresProvider);
      ref.invalidate(feeSummariesProvider);
      ref.invalidate(adminSetupStatusProvider);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Fee structure deleted.'),
            backgroundColor: AppColors.error));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'),
            backgroundColor: AppColors.error));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.structure;

    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      decoration: mindForgeCardDecoration(),
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // ── Header row ──────────────────────────────────────────────
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Grade ${s.grade}',
                        style: Theme.of(context).textTheme.titleMedium),
                    // Optional-subject fees apply only to the students who
                    // take them, so the sum of every line overstated what a
                    // student owes (#23). Show the range instead.
                    Text(
                        s.totalAmount > s.baseAmount
                            ? '${formatInr(s.baseAmount)} – ${formatInr(s.totalAmount)}'
                            : formatInr(s.totalAmount),
                        style:       TextStyle(
                            fontWeight: FontWeight.bold,
                            fontSize: 18,
                            color: AppColors.primary)),
                    if (s.totalAmount > s.baseAmount)
                      const Text('Base fee, plus any optional subjects taken',
                          style: TextStyle(
                              fontSize: 11, color: AppColors.textSecondary)),
                  ],
                ),
              ),
              IconButton(
                icon: Icon(
                  _editing ? Icons.close : Icons.edit_outlined,
                  color: _editing ? AppColors.textSecondary : AppColors.primary,
                  size: 20,
                ),
                tooltip: _editing ? 'Cancel' : 'Edit',
                onPressed: _toggleEditing,
              ),
              IconButton(
                icon: const Icon(Icons.delete_outline,
                    color: AppColors.error, size: 20),
                tooltip: 'Delete',
                onPressed: _delete,
              ),
            ],
          ),

          // ── Read-only breakdown ──────────────────────────────────────
          if (!_editing) ...[
            const SizedBox(height: 8),
            if (s.baseAmount > 0) _AmountRow('Base', s.baseAmount),
            if (s.economicsFee > 0) _AmountRow('Economics', s.economicsFee),
            if (s.computerFee > 0) _AmountRow('Computer', s.computerFee),
            if (s.aiFee > 0) _AmountRow('AI', s.aiFee),
          ],

          // ── Inline edit form ─────────────────────────────────────────
          if (_editing) ...[
            const Divider(height: 20),
            _FeeField(ctrl: _baseCtrl, label: 'Base Amount'),
            _FeeField(ctrl: _econCtrl, label: 'Economics Fee'),
            _FeeField(ctrl: _compCtrl, label: 'Computer Fee'),
            _FeeField(ctrl: _aiCtrl, label: 'AI Fee'),
            const SizedBox(height: 12),
            SizedBox(
              height: 40,
              child: ElevatedButton.icon(
                icon: _saving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(
                            strokeWidth: 2, color: Colors.white))
                    : const Icon(Icons.save, size: 18),
                label: Text(_saving ? 'Saving…' : 'Save Changes'),
                onPressed: _saving ? null : _save,
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _AmountRow extends StatelessWidget {
  final String label;
  final double amount;
  const _AmountRow(this.label, this.amount);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label,
              style: const TextStyle(
                  color: AppColors.textSecondary, fontSize: 13)),
          Text(formatInr(amount),
              style: const TextStyle(fontSize: 13)),
        ],
      ),
    );
  }
}


// ─────────────────────────────────────────────────────────────────────────────
// Payment log tile — supports inline edit and delete
// ─────────────────────────────────────────────────────────────────────────────

class _PaymentLogTile extends ConsumerStatefulWidget {
  final Map<String, dynamic> payment;
  final VoidCallback onChanged;

  const _PaymentLogTile({
    super.key,
    required this.payment,
    required this.onChanged,
  });

  @override
  ConsumerState<_PaymentLogTile> createState() => _PaymentLogTileState();
}

class _PaymentLogTileState extends ConsumerState<_PaymentLogTile> {
  bool _editing = false;
  bool _saving = false;
  final _amountCtrl = TextEditingController();
  final _notesCtrl = TextEditingController();

  /// Open the form on what's saved now, not on what an earlier, cancelled edit
  /// left or what it was when the list first loaded.
  void _startEditing() {
    _amountCtrl.text = editableAmount(widget.payment['amount'] as num);
    _notesCtrl.text = widget.payment['notes'] as String? ?? '';
    setState(() => _editing = true);
  }

  @override
  void dispose() {
    _amountCtrl.dispose();
    _notesCtrl.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_saving) return;
    final amount = double.tryParse(_amountCtrl.text.trim());
    if (amount == null || amount <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Enter a valid amount.'),
          backgroundColor: AppColors.error));
      return;
    }
    setState(() => _saving = true);
    try {
      final api = ref.read(apiClientProvider);
      await api.updateFeePayment(
          widget.payment['id'] as int, amount, _notesCtrl.text.trim());
      setState(() => _editing = false);
      widget.onChanged();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _delete() async {
    final confirmed = await showDialog<bool>(
      context: context,
      useRootNavigator: false,
      builder: (_) => AlertDialog(
        title: const Text('Delete Payment'),
        content: Text(
            'Delete this payment of ${formatInr((widget.payment['amount'] as num).toDouble())}? This cannot be undone.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.error),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      final api = ref.read(apiClientProvider);
      await api.deleteFeePayment(widget.payment['id'] as int);
      widget.onChanged();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Error: ${apiErrorMessage(e)}'), backgroundColor: AppColors.error));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final amount = (widget.payment['amount'] as num).toDouble();
    final date = DateTime.parse(widget.payment['paid_at'] as String).toLocal();
    final notes = widget.payment['notes'] as String?;

    return Container(
      margin: const EdgeInsets.only(bottom: 6),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: AppColors.surface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(
            color: _editing ? AppColors.primary : AppColors.divider,
            width: _editing ? 1.5 : 1),
      ),
      child: _editing
          ? Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _amountCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Amount (₹)',
                          prefixIcon: Icon(Icons.currency_rupee, size: 16),
                          isDense: true,
                        ),
                        keyboardType: const TextInputType.numberWithOptions(
                            decimal: true),
                        inputFormatters: [DecimalInputFormatter.money()],
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: TextField(
                        controller: _notesCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Notes',
                          prefixIcon: Icon(Icons.note_outlined, size: 16),
                          isDense: true,
                        ),
                        inputFormatters: const [
                          CodePointLimit(1000)
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    TextButton(
                      onPressed: () => setState(() => _editing = false),
                      child: const Text('Cancel'),
                    ),
                    const SizedBox(width: 8),
                    SizedBox(
                      height: 34,
                      child: ElevatedButton.icon(
                        icon: _saving
                            ? const SizedBox(
                                width: 14,
                                height: 14,
                                child: CircularProgressIndicator(
                                    strokeWidth: 2, color: Colors.white))
                            : const Icon(Icons.save, size: 15),
                        label: Text(_saving ? 'Saving…' : 'Save'),
                        style: ElevatedButton.styleFrom(
                            backgroundColor: AppColors.success,
                            padding: const EdgeInsets.symmetric(
                                horizontal: 12)),
                        onPressed: _saving ? null : _save,
                      ),
                    ),
                  ],
                ),
              ],
            )
          : Row(
              children: [
                const Icon(Icons.check_circle,
                    size: 16, color: AppColors.success),
                const SizedBox(width: 8),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(formatInr(amount),
                          style: const TextStyle(
                              fontWeight: FontWeight.w600, fontSize: 13)),
                      if (notes != null && notes.isNotEmpty)
                        Text(notes,
                            style: const TextStyle(
                                fontSize: 11,
                                color: AppColors.textSecondary)),
                      Text(DateFormat('dd MMM yyyy').format(date),
                          style: const TextStyle(
                              fontSize: 11,
                              color: AppColors.textMuted)),
                    ],
                  ),
                ),
                IconButton(
                  icon:       Icon(Icons.edit_outlined,
                      size: 16, color: AppColors.primary),
                  tooltip: 'Edit',
                  padding: EdgeInsets.zero,
                  constraints: const BoxConstraints(),
                  onPressed: _startEditing,
                ),
                const SizedBox(width: 4),
                IconButton(
                  icon: const Icon(Icons.delete_outline,
                      size: 16, color: AppColors.error),
                  tooltip: 'Delete',
                  padding: EdgeInsets.zero,
                  constraints: const BoxConstraints(),
                  onPressed: _delete,
                ),
              ],
            ),
    );
  }
}


/// Fee structures and payments belong to an academic year. Before the school
/// has started one, the screen used to offer a guessed year (B-03); point the
/// admin at starting the year instead.
class _NeedsAcademicYear extends ConsumerWidget {
  final Widget child;
  const _NeedsAcademicYear({required this.child});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final year = ref.watch(currentAcademicYearProvider);
    if (year.isLoading || year.hasError || year.valueOrNull != null) return child;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.event_note_outlined,
                size: 48, color: AppColors.textMuted),
            const SizedBox(height: 12),
            const Text('Start the academic year first',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            const Text(
              'Fees are set and collected per academic year.',
              textAlign: TextAlign.center,
              style: TextStyle(color: AppColors.textSecondary),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: () =>
                  context.go('${RouteNames.adminDashboard}/academic-year'),
              child: const Text('Go to Academic Year'),
            ),
          ],
        ),
      ),
    );
  }
}
