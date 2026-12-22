import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/fees.dart';
import '../theme/app_theme.dart';
import '../utils/currency.dart';
import '../utils/upi_link.dart';
import 'qr_view.dart';

/// "Pay ₹25,000" on the student and parent Pay tabs: opens the phone's UPI app
/// with the school's UPI ID, the amount and the student's name filled in, or
/// shows the same as a QR code. The amount starts at the balance and can be
/// lowered to pay in parts.
///
/// The app is never told whether the money arrived, so nothing here marks a
/// fee as paid; the note says the school does that.
class UpiPayCard extends StatefulWidget {
  final StudentFeeSummaryModel fees;
  final PaymentInfoModel info;

  /// Opens the link; replaced in tests.
  final Future<bool> Function(Uri uri)? launcher;

  const UpiPayCard(
      {super.key, required this.fees, required this.info, this.launcher});

  /// Something is owed and there is a UPI ID to pay it to.
  static bool canShow(StudentFeeSummaryModel fees, PaymentInfoModel info) =>
      info.upiId != null && fees.feeSet && fees.balanceDue > 0;

  @override
  State<UpiPayCard> createState() => _UpiPayCardState();
}

class _UpiPayCardState extends State<UpiPayCard> {
  late final TextEditingController _amount =
      TextEditingController(text: editableAmount(widget.fees.balanceDue));

  // UPI apps are on phones; a computer gets the QR code to scan instead.
  bool get _isPhone =>
      defaultTargetPlatform == TargetPlatform.android ||
      defaultTargetPlatform == TargetPlatform.iOS;
  late bool _showQr = !_isPhone;

  @override
  void didUpdateWidget(UpiPayCard old) {
    super.didUpdateWidget(old);
    // Another child, or a payment was recorded: start from the new balance.
    if (old.fees.studentId != widget.fees.studentId ||
        old.fees.balanceDue != widget.fees.balanceDue) {
      _amount.text = editableAmount(widget.fees.balanceDue);
    }
  }

  @override
  void dispose() {
    _amount.dispose();
    super.dispose();
  }

  double? get _value => double.tryParse(_amount.text.trim());

  String? get _problem {
    final v = _value;
    if (v == null || v < 1) return 'Enter ₹1 or more';
    if (v > widget.fees.balanceDue + 0.001) {
      return 'Only ${formatInr(widget.fees.balanceDue)} is due';
    }
    return null;
  }

  String _link(double amount) => upiPayLink(
        upiId: widget.info.upiId!,
        payeeName: widget.info.accountHolder ?? 'School fees',
        amount: amount,
        note: feeNote(
          studentName: widget.fees.studentName,
          grade: widget.fees.grade,
          year: widget.fees.academicYear,
        ),
      );

  Future<void> _pay(double amount) async {
    final open = widget.launcher ??
        (Uri u) => launchUrl(u, mode: LaunchMode.externalApplication);
    var opened = false;
    try {
      opened = await open(Uri.parse(_link(amount)));
    } catch (_) {
      // No UPI app on this phone: Android throws, iOS returns false.
    }
    if (opened || !mounted) return;
    setState(() => _showQr = true);
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(const SnackBar(
          content: Text('No UPI app opened. Scan the QR code from another '
              'phone, or copy the UPI ID.')));
  }

  @override
  Widget build(BuildContext context) {
    final problem = _problem;
    final amount = problem == null ? _value : null;
    final note = feeNote(
        studentName: widget.fees.studentName,
        grade: widget.fees.grade,
        year: widget.fees.academicYear);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          controller: _amount,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          inputFormatters: [
            FilteringTextInputFormatter.allow(RegExp(r'^\d{0,8}(\.\d{0,2})?')),
          ],
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            labelText: 'Amount to pay',
            prefixText: '₹ ',
            errorText: problem,
            helperText: 'Lower it to pay in parts',
          ),
        ),
        const SizedBox(height: 12),
        if (_isPhone) ...[
          FilledButton.icon(
            onPressed: amount == null ? null : () => _pay(amount),
            icon: const Icon(Icons.open_in_new, size: 18),
            label: Text(amount == null
                ? 'Pay with UPI'
                : 'Pay ${formatInr(amount)} with UPI'),
          ),
          TextButton(
            onPressed: () => setState(() => _showQr = !_showQr),
            child: Text(_showQr ? 'Hide QR code' : 'Show QR code instead'),
          ),
        ],
        if (_showQr && amount != null) ...[
          const SizedBox(height: 4),
          Center(
            // White margin: scanners need a quiet zone round the code.
            child: Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white,
                border: Border.all(color: AppColors.divider, width: 2),
                borderRadius: BorderRadius.circular(12),
              ),
              child: QrView(
                data: _link(amount),
                size: 200,
                semanticLabel: 'QR code to pay ${formatInr(amount)} by UPI',
              ),
            ),
          ),
          const SizedBox(height: 8),
          Text('Scan with any UPI app to pay ${formatInr(amount)}',
              textAlign: TextAlign.center,
              style: const TextStyle(
                  fontWeight: FontWeight.w600,
                  fontSize: 13,
                  color: AppColors.textSecondary)),
        ],
        const SizedBox(height: 10),
        Text(
          'Payment note: $note\n'
          'Check the name in your UPI app before you pay. The school checks '
          'its bank and then updates your balance here, so it won\'t change '
          'straight away.',
          style: const TextStyle(
              fontSize: 12, height: 1.4, color: AppColors.textSecondary),
        ),
      ],
    );
  }
}
