import 'package:flutter/foundation.dart';
import 'package:image_picker/image_picker.dart';

/// Picks an image and returns its bytes + filename, or `null` if the user
/// cancelled.
///
/// Web caveat: we deliberately skip client-side `imageQuality` downscaling on
/// web. `image_picker_for_web`'s resizer re-encodes the picked file via a
/// canvas and then calls `URL.revokeObjectURL(...)` on the picked blob URL.
/// Because `XFile.readAsBytes()` on web lazily re-fetches that blob URL, the
/// read then fails with "Could not load Blob from its URL. Has it been
/// revoked?". Skipping the resize keeps the original blob URL alive so the
/// read succeeds. We lose nothing meaningful: the backend strips EXIF,
/// re-encodes the image, and enforces the size cap server-side. Native
/// platforms keep client-side downscaling, where the picker works correctly.
///
/// [maxDimension] caps the longer side on native. Without it a photo from a
/// recent iPhone (24–48 MP) stays full size even at quality 80 — several MB
/// over the server's 5 MB cap — and the upload was refused with 413. 1600 px
/// is plenty for an avatar; the logo and payment QR pass 2048.
Future<({Uint8List bytes, String name})?> pickImageBytes(
  ImagePicker picker, {
  ImageSource source = ImageSource.gallery,
  int imageQuality = 85,
  double maxDimension = 1600,
}) async {
  final picked = await picker.pickImage(
    source: source,
    imageQuality: kIsWeb ? null : imageQuality,
    maxWidth: kIsWeb ? null : maxDimension,
    maxHeight: kIsWeb ? null : maxDimension,
  );
  if (picked == null) return null;
  final bytes = await picked.readAsBytes();
  return (bytes: bytes, name: picked.name);
}
