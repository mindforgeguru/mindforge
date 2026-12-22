import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:intl/intl.dart';

import '../../../core/models/fees.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/utils/responsive.dart';
import '../../../core/utils/currency.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../providers/student_provider.dart';
import '../widgets/student_scaffold.dart';
import '../../../core/widgets/school_logo.dart';
import '../../../core/security/screen_security.dart';
import '../../../core/widgets/payment_detail_row.dart';
import '../../../core/widgets/upi_pay_card.dart';

class StudentFeesScreen extends ConsumerWidget {
  const StudentFeesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // Fees and marks: not capturable. See ScreenSecurity.
    return SecureScreen(child: _buildBody(context, ref));
  }

  Widget _buildBody(BuildContext context, WidgetRef ref) {
    final feesAsync = ref.watch(studentFeesProvider);
    final isWide = MediaQuery.of(context).size.width >= 900;

    Widget buildBody() => feesAsync.when(
          loading: () => const ShimmerCards(count: 3, cardHeight: 140, scrollable: true),
          error: (e, _) => ErrorView(
            error: e,
            onRetry: () => ref.invalidate(studentFeesProvider),
          ),
          data: (raw) {
            final fees = StudentFeeSummaryModel.fromJson(raw);
            return DefaultTabController(
              length: 2,
              child: Column(
                children: [
                  Container(
                    color: AppColors.primary,
                    child:       TabBar(
                      labelColor: Colors.white,
                      unselectedLabelColor: Colors.white60,
                      indicatorColor: AppColors.accent,
                      tabs: const [
                        Tab(
                            icon: Icon(Icons.receipt_long_outlined),
                            text: 'Summary'),
                        Tab(
                            icon: Icon(Icons.payment_outlined), text: 'Pay'),
                      ],
                    ),
                  ),
                  Expanded(
                    child: TabBarView(
                      children: [
                        _SummaryTab(
                            fees: fees,
                            onRefresh: () async =>
                                ref.invalidate(studentFeesProvider)),
                        _PayTab(
                            fees: fees,
                            onRefresh: () async =>
                                ref.invalidate(studentFeesProvider)),
                      ],
                    ),
                  ),
                ],
              ),
            );
          },
        );

    return StudentScaffold(
      wideContent: isWide,
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Text(
          'Fees',
          style: GoogleFonts.poppins(
              fontSize: 16,
              fontWeight: FontWeight.w700,
              color: Colors.white),
        ),
        backgroundColor: AppColors.primary,
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: Container(
              width: 32,
              height: 32,
              decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(6)),
              padding: const EdgeInsets.all(3),
              child:
                  SchoolLogo(fit: BoxFit.contain),
            ),
          ),
        ],
      ),
      body: isWide
          ? Padding(
              padding: const EdgeInsets.fromLTRB(48, 28, 48, 28),
              child: Center(
                child: SizedBox(
                  width: MediaQuery.of(context).size.width * 0.55,
                  child: Container(
                    decoration: mindForgeCardDecoration(),
                    clipBehavior: Clip.antiAlias,
                    child: buildBody(),
                  ),
                ),
              ),
            )
          : buildBody(),
    );
  }
}

// ── Tab 1: Fee Summary + Payment History ──────────────────────────────────────

class _SummaryTab extends StatelessWidget {
  final StudentFeeSummaryModel fees;
  final Future<void> Function() onRefresh;
  const _SummaryTab({required this.fees, required this.onRefresh});

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: onRefresh,
      child: SingleChildScrollView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: EdgeInsets.fromLTRB(
          16, 16, 16, MediaQuery.of(context).padding.bottom + 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _BalanceSummaryCard(fees: fees),
          const SizedBox(height: 16),
          Text('Payment History',
              style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 8),
          if (fees.payments.isEmpty)
            Container(
              padding: const EdgeInsets.all(24),
              decoration: mindForgeCardDecoration(),
              child: const Center(
                child: Text('No payments recorded yet.',
                    style: TextStyle(color: AppColors.textSecondary)),
              ),
            )
          else
            ...fees.payments.map((p) => _PaymentTile(payment: p)),
        ],
      ),
      ),
    );
  }
}

// ── Tab 2: Payment Info + QR Code ─────────────────────────────────────────────

class _PayTab extends StatelessWidget {
  final StudentFeeSummaryModel fees;
  final Future<void> Function() onRefresh;
  const _PayTab({required this.fees, required this.onRefresh});

  @override
  Widget build(BuildContext context) {
    final options = fees.paymentOptions;

    if (options.isEmpty) {
      return RefreshIndicator(
        onRefresh: onRefresh,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          children: const [
            Padding(
              padding: EdgeInsets.all(32),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.account_balance_outlined,
                      size: 64, color: AppColors.textSecondary),
                  SizedBox(height: 16),
                  Text(
                    'Payment details not set up yet.\nPlease contact the admin.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: AppColors.textSecondary),
                  ),
                ],
              ),
            ),
          ],
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: onRefresh,
      child: SingleChildScrollView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: EdgeInsets.fromLTRB(
          16, 16, 16, MediaQuery.of(context).padding.bottom + 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Balance due reminder
          if (fees.balanceDue > 0) ...[
            Container(
              padding:
                  const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: BoxDecoration(
                color: AppColors.error.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.error.withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.warning_amber_rounded,
                      color: AppColors.error, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Balance Due: ${formatInr(fees.balanceDue)}',
                      style: const TextStyle(
                          color: AppColors.error,
                          fontWeight: FontWeight.bold),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),
          ],
          // Nothing to pay: say so, or a parent may send a guessed amount
          // to the account below (QA 2026-12-16).
          if (!fees.feeSet || fees.balanceDue <= 0) ...[
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              decoration: BoxDecoration(
                color: AppColors.info.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.info.withValues(alpha: 0.3)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.info_outline, color: AppColors.info, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      !fees.feeSet
                          ? "The school hasn't set the fee for ${fees.academicYear} yet, so there's nothing to pay yet."
                          : 'The fee for ${fees.academicYear} is paid in full.',
                      style: const TextStyle(color: AppColors.info),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),
          ],
          for (int i = 0; i < options.length; i++) ...[
            _PaymentOptionCard(fees: fees, info: options[i]),
            if (i < options.length - 1) const SizedBox(height: 16),
          ],
        ],
      ),
      ),
    );
  }
}

class _PaymentOptionCard extends StatelessWidget {
  final StudentFeeSummaryModel fees;
  final PaymentInfoModel info;
  const _PaymentOptionCard({required this.fees, required this.info});

  @override
  Widget build(BuildContext context) {
    final hasBankDetails = info.bankName != null ||
        info.branch != null ||
        info.accountHolder != null ||
        info.accountNumber != null ||
        info.ifsc != null;
    final hasUpi = info.upiId != null || info.qrCodeUrl != null;

    return Container(
      decoration:
          mindForgeCardDecoration(color: AppColors.primary.withValues(alpha: 0.02)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 8),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 14,
                  backgroundColor: AppColors.primary.withValues(alpha: 0.15),
                  child: Text('${info.slot}',
                      style:       TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.bold,
                          color: AppColors.primary)),
                ),
                const SizedBox(width: 10),
                Text(
                  info.label ?? 'Option ${info.slot}',
                  style: Theme.of(context)
                      .textTheme
                      .titleMedium
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
              ],
            ),
          ),
          const Divider(height: 1),
          Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (hasBankDetails) ...[
                  Row(children: [
                          Icon(Icons.account_balance,
                        color: AppColors.primary, size: 16),
                    const SizedBox(width: 6),
                          Text('Bank Transfer',
                        style: TextStyle(
                            fontWeight: FontWeight.w600,
                            fontSize: 13,
                            color: AppColors.primary)),
                  ]),
                  const SizedBox(height: 10),
                  if (info.bankName != null)
                    PaymentDetailRow(
                        icon: Icons.account_balance_outlined,
                        label: 'Bank',
                        value: info.bankName!),
                  if (info.branch != null)
                    PaymentDetailRow(
                        icon: Icons.location_city_outlined,
                        label: 'Branch',
                        value: info.branch!),
                  if (info.accountHolder != null)
                    PaymentDetailRow(
                        icon: Icons.person_outline,
                        label: 'Account Holder',
                        value: info.accountHolder!),
                  if (info.accountNumber != null)
                    PaymentDetailRow(
                        icon: Icons.credit_card_outlined,
                        label: 'Account Number',
                        value: info.accountNumber!),
                  if (info.ifsc != null)
                    PaymentDetailRow(
                        icon: Icons.tag, label: 'IFSC', value: info.ifsc!),
                ],
                if (hasUpi) ...[
                  if (hasBankDetails) const SizedBox(height: 14),
                  Row(children: [
                          Icon(Icons.qr_code_2,
                        color: AppColors.secondary, size: 16),
                    const SizedBox(width: 6),
                          Text('UPI Payment',
                        style: TextStyle(
                            fontWeight: FontWeight.w600,
                            fontSize: 13,
                            color: AppColors.secondaryText)),
                  ]),
                  const SizedBox(height: 10),
                  if (info.upiId != null)
                    PaymentDetailRow(
                        icon: Icons.qr_code,
                        label: 'UPI ID',
                        value: info.upiId!),
                  if (UpiPayCard.canShow(fees, info)) ...[
                    const SizedBox(height: 12),
                    UpiPayCard(fees: fees, info: info),
                  ],
                  if (info.qrCodeUrl != null) ...[
                    const SizedBox(height: 12),
                    // Two codes on one card: say which has the amount in it.
                    Text(
                        UpiPayCard.canShow(fees, info)
                            ? "School's own QR code (type the amount yourself)"
                            : 'Scan to Pay',
                        style: const TextStyle(
                            fontWeight: FontWeight.w600,
                            color: AppColors.textSecondary,
                            fontSize: 13)),
                    const SizedBox(height: 10),
                    Center(
                      child: Container(
                        width:
                            R.fluid(context, 200, min: 150, max: 240),
                        height:
                            R.fluid(context, 200, min: 150, max: 240),
                        decoration: BoxDecoration(
                          border: Border.all(
                              color: AppColors.divider, width: 2),
                          borderRadius: BorderRadius.circular(12),
                          color: Colors.white,
                        ),
                        child: ClipRRect(
                          borderRadius: BorderRadius.circular(10),
                          child: CachedNetworkImage(
                            imageUrl: info.qrCodeUrl!,
                            fit: BoxFit.contain,
                            placeholder: (_, __) => const Center(
                                child: CircularProgressIndicator()),
                            errorWidget: (_, __, ___) => const Center(
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(Icons.broken_image_outlined,
                                      size: 48,
                                      color: AppColors.textSecondary),
                                  SizedBox(height: 8),
                                  Text('Could not load QR',
                                      style: TextStyle(
                                          color: AppColors.textSecondary,
                                          fontSize: 12)),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// ── Shared widgets ─────────────────────────────────────────────────────────────

class _BalanceSummaryCard extends StatelessWidget {
  final StudentFeeSummaryModel fees;
  const _BalanceSummaryCard({required this.fees});

  @override
  Widget build(BuildContext context) {
    final isDue = fees.balanceDue > 0;
    final hasBreakdown = fees.totalFee > 0;

    final breakdownItems = <(String, double)>[
      if (fees.baseAmount > 0) ('Base Fee', fees.baseAmount),
      if (fees.economicsFee > 0) ('Economics', fees.economicsFee),
      if (fees.computerFee > 0) ('Computer Applications', fees.computerFee),
      if (fees.aiFee > 0) ('Artificial Intelligence', fees.aiFee),
    ];

    return Container(
      padding: const EdgeInsets.all(20),
      decoration: mindForgeCardDecoration(
          color: !fees.feeSet
              ? null
              : isDue
                  ? AppColors.error.withValues(alpha: 0.04)
                  : AppColors.success.withValues(alpha: 0.04)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Fee Summary',
                  style: Theme.of(context).textTheme.titleMedium),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: AppColors.primary.withValues(alpha: 0.1),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(fees.academicYear,
                    style:       TextStyle(
                        fontSize: 12,
                        color: AppColors.primary,
                        fontWeight: FontWeight.bold)),
              ),
            ],
          ),
          Text('Grade ${fees.grade}',
              style: const TextStyle(
                  color: AppColors.textMuted, fontSize: 13)),
          const SizedBox(height: 16),
          if (hasBreakdown && breakdownItems.isNotEmpty) ...[
            Text('Fee Breakdown',
                style: Theme.of(context)
                    .textTheme
                    .labelMedium
                    ?.copyWith(color: AppColors.textMuted)),
            const SizedBox(height: 8),
            ...breakdownItems.map((item) => _FeeRow(
                  label: '  ${item.$1}',
                  amount: item.$2,
                  color: AppColors.textSecondary,
                  isSmall: true,
                )),
            const Divider(height: 16),
          ],
          if (!fees.feeSet) ...[
            Text(
              "The school hasn't set the fee for ${fees.academicYear} yet.",
              style: const TextStyle(
                  color: AppColors.textSecondary, fontSize: 14),
            ),
            if (fees.totalPaid > 0)
              _FeeRow(
                  label: 'Amount Paid',
                  amount: fees.totalPaid,
                  color: AppColors.success),
          ] else ...[
            _FeeRow(
                label: 'Total Fee',
                amount: fees.totalFee,
                color: AppColors.textPrimary,
                isBold: true),
            _FeeRow(
                label: 'Amount Paid',
                amount: fees.totalPaid,
                color: AppColors.success),
            const Divider(height: 16),
            _FeeRow(
                label: 'Balance Due',
                amount: fees.balanceDue,
                color: isDue ? AppColors.error : AppColors.success,
                isBold: true),
            // Paid beyond the fee, e.g. after an optional subject was
            // dropped: the school owes it back.
            if (fees.refundDue > 0)
              _FeeRow(
                  label: 'Refund Due',
                  amount: fees.refundDue,
                  color: AppColors.warning,
                  isBold: true),
          ],
        ],
      ),
    );
  }
}

class _FeeRow extends StatelessWidget {
  final String label;
  final double amount;
  final Color color;
  final bool isBold;
  final bool isSmall;

  const _FeeRow({
    required this.label,
    required this.amount,
    required this.color,
    this.isBold = false,
    this.isSmall = false,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label,
              style: TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: isSmall ? 13 : null,
                  fontWeight: isBold ? FontWeight.bold : null)),
          Text(formatInr(amount),
              style: TextStyle(
                  color: color,
                  fontWeight:
                      isBold ? FontWeight.bold : FontWeight.w500,
                  fontSize: isBold ? 16 : (isSmall ? 13 : 14))),
        ],
      ),
    );
  }
}


class _PaymentTile extends StatelessWidget {
  final FeePaymentModel payment;
  const _PaymentTile({required this.payment});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      decoration: mindForgeCardDecoration(),
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: AppColors.success.withValues(alpha: 0.15),
          child: const Icon(Icons.check, color: AppColors.success),
        ),
        title: Text(formatInr(payment.amount),
            style: const TextStyle(
                fontWeight: FontWeight.bold, fontSize: 16)),
        subtitle:
            Text(DateFormat('dd MMM yyyy').format(payment.paidAt)),
        trailing: payment.notes != null
            ? Tooltip(
                message: payment.notes!,
                child: const Icon(Icons.info_outline,
                    color: AppColors.textMuted),
              )
            : null,
      ),
    );
  }
}
