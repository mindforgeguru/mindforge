/// Holds a tapped notification's screen until the saved sign-in is restored.
///
/// A tap that opens a closed app is handled at the first frame, but on a
/// phone the saved login comes out of the keychain ~50 ms later (measured on
/// the iOS simulator, 2026-12-12). Opening the screen then hit the router's
/// "not signed in" rule, which sent the user to /login and on to home, so the
/// notification's screen was lost.
class PendingRoute {
  String? _route;

  /// The route to open now, or null when it has to wait for sign-in.
  String? offer(String route, {required bool signedIn}) {
    if (signedIn) return route;
    _route = route;
    return null;
  }

  /// Call on every sign-in change; returns the waiting route once signed in.
  String? onAuthChanged({required bool signedIn}) {
    final route = _route;
    if (!signedIn || route == null) return null;
    _route = null;
    return route;
  }
}
