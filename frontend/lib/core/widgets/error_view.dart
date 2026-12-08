import 'package:dio/dio.dart';
import 'package:flutter/material.dart';

import '../utils/api_error.dart';
import '../theme/app_theme.dart';

/// A friendly full-area error state with a retry button.
/// Replaces the raw Dio exception text shown by default Riverpod error widgets.
class ErrorView extends StatelessWidget {
  final Object error;
  final VoidCallback onRetry;
  final String? message;

  const ErrorView({
    super.key,
    required this.error,
    required this.onRetry,
    this.message,
  });

  String get _friendlyMessage {
    if (message != null) return message!;
    // A refusal carries the server's own reason ("This school's access has
    // been suspended", "Test not found"). Guessing from the exception's text
    // turned every 4xx into "Server error", because Dio's message for any
    // bad response mentions the server.
    final e = error;
    if (e is DioException) {
      final status = e.response?.statusCode;
      if (status == 401) return 'Session expired. Please log in again.';
      if (status != null && status >= 400 && status < 500) {
        return apiErrorMessage(e);
      }
      if (status != null && status >= 500) {
        return 'Server error. Please try again in a moment.';
      }
    }
    final s = error.toString().toLowerCase();
    if (s.contains('connection') || s.contains('socket') || s.contains('network')) {
      return "Can't reach MindForge right now.\nCheck your internet connection, or try again in a minute.";
    }
    if (s.contains('timeout')) {
      return 'The request timed out.\nPlease try again.';
    }
    if (s.contains('401') || s.contains('unauthorized')) {
      return 'Session expired. Please log in again.';
    }
    if (s.contains('500') || s.contains('server')) {
      return 'Server error. Please try again in a moment.';
    }
    return 'Something went wrong.\nPlease try again.';
  }

  /// The no-Wi-Fi icon only when the phone couldn't reach the server: under
  /// a refusal ("Presentation not found.") it read as "you're offline".
  IconData get _icon {
    final e = error;
    if (e is DioException) {
      final status = e.response?.statusCode;
      if (status != null && status >= 500) return Icons.cloud_off_outlined;
      if (status != null && status >= 400) return Icons.info_outline_rounded;
    }
    if (message != null) return Icons.info_outline_rounded;
    final s = error.toString().toLowerCase();
    if (s.contains('connection') || s.contains('socket') ||
        s.contains('network') || s.contains('timeout')) {
      return Icons.wifi_off_rounded;
    }
    return Icons.error_outline_rounded;
  }

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(_icon, size: 52, color: AppColors.textMuted),
            const SizedBox(height: 16),
            Text(
              _friendlyMessage,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 15,
                color: AppColors.textSecondary,
                height: 1.5,
              ),
            ),
            const SizedBox(height: 24),
            FilledButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh_rounded, size: 18),
              label: const Text('Try Again'),
              style: FilledButton.styleFrom(
                backgroundColor: AppColors.primary,
                padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
