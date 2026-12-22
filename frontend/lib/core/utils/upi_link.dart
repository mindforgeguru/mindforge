/// The standard UPI payment link: phones open it in GPay, PhonePe, etc., and
/// the same text as a QR code is scanned by them, with everything filled in.
///
/// It only fills in the payer's app. Nothing comes back: the school still
/// checks its bank and records the payment.
String upiPayLink({
  required String upiId,
  required String payeeName,
  required double amount,
  required String note,
}) {
  // %20, not "+": UPI apps show a "+" as it is. The UPI ID stays raw, since
  // some apps don't decode "%40".
  final pn = Uri.encodeComponent(payeeName.trim());
  final tn = Uri.encodeComponent(note);
  return 'upi://pay?pa=${upiId.trim()}&pn=$pn'
      '&am=${amount.toStringAsFixed(2)}&cu=INR&tn=$tn';
}

/// "Fees asha rao Grade 9 2026-27": letters, digits, spaces and hyphens only
/// (banks drop or refuse other signs), 50 characters at most. A long name is
/// what gets shortened, so the grade and year always show.
String feeNote({String? studentName, required int grade, required String year}) {
  String clean(String s) => s
      .replaceAll(RegExp(r'[^\p{L}\p{M}\p{N}\- ]', unicode: true), ' ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
  final tail = clean('Grade $grade $year');
  var name = clean(studentName ?? '');
  final room = 50 - 'Fees '.length - tail.length - 1;
  if (name.length > room) name = name.substring(0, room).trim();
  return ['Fees', if (name.isNotEmpty) name, tail].join(' ');
}
