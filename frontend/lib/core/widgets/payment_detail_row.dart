import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../theme/app_theme.dart';

/// One line of the school's payment details ("UPI ID: ..."), on the student
/// and parent Pay tabs.
///
/// The value wraps and copies on tap. It used to be one line cut off with
/// "...", so on an iPhone SE a UPI ID like "greenwoodacademy.fees@okhdfc..."
/// couldn't be read, and nothing could be copied into a banking app
/// (2026-12-10).
class PaymentDetailRow extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;

  const PaymentDetailRow(
      {super.key, required this.icon, required this.label, required this.value});

  Future<void> _copy(BuildContext context) async {
    await Clipboard.setData(ClipboardData(text: value));
    if (!context.mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(
        content: Text('$label copied'),
        duration: const Duration(seconds: 2),
        behavior: SnackBarBehavior.floating,
      ));
  }

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: '$label: $value. Tap to copy.',
      excludeSemantics: true,
      child: InkWell(
        onTap: () => _copy(context),
        borderRadius: BorderRadius.circular(6),
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 5),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: 1),
                child: Icon(icon, size: 16, color: AppColors.textMuted),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text.rich(
                  TextSpan(children: [
                    TextSpan(
                        text: '$label: ',
                        style: const TextStyle(
                            color: AppColors.textMuted, fontSize: 13)),
                    TextSpan(
                        text: value,
                        style: const TextStyle(
                            fontWeight: FontWeight.w600, fontSize: 13)),
                  ]),
                ),
              ),
              const SizedBox(width: 6),
              const Padding(
                padding: EdgeInsets.only(top: 1),
                child: Icon(Icons.copy_rounded,
                    size: 14, color: AppColors.textMuted),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
