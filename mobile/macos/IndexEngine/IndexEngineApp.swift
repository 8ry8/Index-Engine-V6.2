import SwiftUI

/// Native macOS shell for the EFNAI V9.1.0.1 engine.
///
/// This app wraps the canonical single-file SPA at `v9/index.html`. It does not
/// re-implement nomenclature policy: there is exactly one engine, bundled as a
/// local web asset. See `docs/GUIDE-MACOS.md`.
@main
struct IndexEngineApp: App {

    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @StateObject private var model = BrowserModel()

    var body: some Scene {
        WindowGroup("Index Engine") {
            ContentView(model: model)
                .frame(minWidth: 1000, minHeight: 680)
        }
        .defaultSize(width: 1480, height: 980)
        .commands {
            // A single-window document app has no "New" concept to offer.
            CommandGroup(replacing: .newItem) { }
            CommandGroup(after: .importExport) {
                Button("Export Ledger CSV…") {
                    NotificationCenter.default.post(name: .indexEngineExportCsv, object: nil)
                }
                .keyboardShortcut("e", modifiers: [.command, .shift])

                Button("Verify Hash Chain") {
                    NotificationCenter.default.post(name: .indexEngineVerifyChain, object: nil)
                }
                .keyboardShortcut("v", modifiers: [.command, .shift])
            }
            CommandGroup(after: .toolbar) {
                Button("Reload Engine") {
                    NotificationCenter.default.post(name: .indexEngineReloadPage, object: nil)
                }
                .keyboardShortcut("r", modifiers: .command)
            }
            CommandMenu("Workspace") {
                workspaceButton("Dashboard", slug: "dashboard", key: "1")
                workspaceButton("Constructor", slug: "constructor", key: "2")
                workspaceButton("Batch Ingestion", slug: "ingest", key: "3")
                workspaceButton("Smart Review Queue", slug: "queue", key: "4")
                workspaceButton("Archive Search", slug: "search", key: "5")
                workspaceButton("Cleanup & Retention", slug: "cleanup", key: "6")
                workspaceButton("Case Packages", slug: "packages", key: "7")
                workspaceButton("Master Ledger", slug: "ledger", key: "8")
                workspaceButton("Settings", slug: "settings", key: "9")
            }
        }
    }

    private func workspaceButton(_ title: String, slug: String, key: KeyEquivalent) -> some View {
        Button(title) {
            NotificationCenter.default.post(
                name: .indexEngineSelectTab,
                object: nil,
                userInfo: ["tab": slug]
            )
        }
        .keyboardShortcut(key, modifiers: .command)
    }
}
