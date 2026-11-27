import Flutter
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)

    // Keeps the screen awake during an online test. Auto-lock sends the app
    // to the background, and leaving the app ends a single-attempt test, so a
    // student reading a long question would otherwise lose the test to the
    // idle timer. See KeepAwake in lib/core/utils/keep_awake.dart.
    if let registrar = engineBridge.pluginRegistry.registrar(forPlugin: "MindForgeKeepAwake") {
      FlutterMethodChannel(
        name: "com.mindforge.mindforge/keep_awake",
        binaryMessenger: registrar.messenger()
      ).setMethodCallHandler { call, result in
        guard call.method == "setKeepAwake" else {
          result(FlutterMethodNotImplemented)
          return
        }
        let args = call.arguments as? [String: Any]
        let enabled = args?["enabled"] as? Bool ?? false
        DispatchQueue.main.async {
          UIApplication.shared.isIdleTimerDisabled = enabled
          result(nil)
        }
      }
    }
  }
}
