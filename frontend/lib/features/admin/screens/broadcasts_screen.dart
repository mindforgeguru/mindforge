import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_fonts/google_fonts.dart';

import '../../../core/api/api_client.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/widgets/broadcast_card.dart';
import '../../../core/utils/broadcast_paging.dart';
import '../../../core/widgets/error_view.dart';
import '../../../core/widgets/load_more_button.dart';
import '../../../core/widgets/shimmer_list.dart';
import '../providers/admin_provider.dart';
import '../widgets/admin_scaffold.dart';

/// Every announcement sent in the school, with delete on each — including
/// ones from teachers who have since left, whom nobody else could remove.
class AdminBroadcastsScreen extends ConsumerWidget {
  const AdminBroadcastsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(adminBroadcastsProvider);
    final pages = ref.watch(adminBroadcastPagesProvider);
    return AdminScaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(title: const Text('Broadcasts')),
      body: async.when(
        // "Load more" re-runs the provider; keep the list on screen.
        skipLoadingOnReload: true,
        loading: () => const ShimmerList(showAvatar: false),
        error: (e, _) => ErrorView(
          error: e,
          onRetry: () => ref.invalidate(adminBroadcastsProvider),
        ),
        data: (list) => RefreshIndicator(
          onRefresh: () async => ref.invalidate(adminBroadcastsProvider),
          child: list.isEmpty
              ? ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  children: [
                    const SizedBox(height: 120),
                    Center(
                      child: Text('No broadcasts have been sent.',
                          style: GoogleFonts.poppins(
                              fontSize: 13, color: AppColors.textMuted)),
                    ),
                  ],
                )
              : ListView.separated(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(14, 12, 14, 24),
                  itemCount: list.length +
                      (broadcastsMayHaveMore(list.length, pages) ? 1 : 0),
                  separatorBuilder: (_, __) => const SizedBox(height: 8),
                  itemBuilder: (_, i) {
                    if (i == list.length) {
                      return LoadMoreButton(
                        loading: async.isLoading,
                        onPressed: () => ref
                            .read(adminBroadcastPagesProvider.notifier)
                            .state = pages + 1,
                      );
                    }
                    final bc = list[i];
                    return BroadcastCard(
                      bc: bc,
                      onDelete: () => confirmDeleteBroadcast(
                        context,
                        bc,
                        () async {
                          await ref
                              .read(apiClientProvider)
                              .deleteAdminBroadcast(bc.id);
                          ref.invalidate(adminBroadcastsProvider);
                        },
                      ),
                    );
                  },
                ),
        ),
      ),
    );
  }
}
