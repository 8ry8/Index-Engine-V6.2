import UIKit
import StoreKit
import Capacitor

@UIApplicationMain
class AppDelegate: UIResponder, UIApplicationDelegate {

    var window: UIWindow?
    private var transactionListener: Task<Void, Never>?

    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        // Observe StoreKit 2 background transaction updates (renewals, Ask-to-Buy approvals).
        transactionListener = Task.detached(priority: .background) {
            for await verificationResult in Transaction.updates {
                if case .verified(let transaction) = verificationResult {
                    await transaction.finish()
                }
            }
        }
        return true
    }

    func applicationWillResignActive(_ application: UIApplication) {
    }

    func applicationDidEnterBackground(_ application: UIApplication) {
    }

    func applicationWillEnterForeground(_ application: UIApplication) {
    }

    func applicationDidBecomeActive(_ application: UIApplication) {
    }

    func applicationWillTerminate(_ application: UIApplication) {
        transactionListener?.cancel()
    }

    func application(_ app: UIApplication, open url: URL, options: [UIApplication.OpenURLOptionsKey: Any] = [:]) -> Bool {
        return ApplicationDelegateProxy.shared.application(app, open: url, options: options)
    }

    func application(_ application: UIApplication, continue userActivity: NSUserActivity, restorationHandler: @escaping ([UIUserActivityRestoring]?) -> Void) -> Bool {
        return ApplicationDelegateProxy.shared.application(application, continue: userActivity, restorationHandler: restorationHandler)
    }

}

/// Subclasses `CAPBridgeViewController` to register the local StoreKit 2 `EfnaiPurchases` plugin.
@objc(EfnaiBridgeViewController)
class EfnaiBridgeViewController: CAPBridgeViewController {
    override open func capacitorDidLoad() {
        super.capacitorDidLoad()
        bridge?.registerPluginInstance(EfnaiPurchasesPlugin())
    }
}

/// StoreKit 2 Capacitor plugin exposed to JavaScript as `Capacitor.Plugins.EfnaiPurchases`.
/// Returns `{ signedTransactionInfo, productId, transactionId, originalTransactionId }` for
/// server-side Apple JWS verification in the `verifyStorePurchase` Firebase Cloud Function.
@objc(EfnaiPurchasesPlugin)
public class EfnaiPurchasesPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "EfnaiPurchasesPlugin"
    public let jsName = "EfnaiPurchases"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "purchase", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "restore", returnType: CAPPluginReturnPromise)
    ]

    @objc public func purchase(_ call: CAPPluginCall) {
        guard let productId = call.getString("productId")?.trimmingCharacters(in: .whitespacesAndNewlines),
              !productId.isEmpty else {
            call.reject("Missing productId.")
            return
        }
        Task {
            do {
                let products = try await Product.products(for: [productId])
                guard let product = products.first else {
                    call.reject("App Store product '\(productId)' is not configured in App Store Connect yet.")
                    return
                }
                let result = try await product.purchase()
                switch result {
                case .success(let verification):
                    switch verification {
                    case .verified(let transaction):
                        let jws = verification.jwsRepresentation
                        await transaction.finish()
                        call.resolve([
                            "signedTransactionInfo": jws,
                            "productId": transaction.productID,
                            "transactionId": String(transaction.id),
                            "originalTransactionId": String(transaction.originalID)
                        ])
                    case .unverified(_, let error):
                        call.reject("StoreKit transaction signature verification failed: \(error.localizedDescription)")
                    }
                case .userCancelled:
                    call.reject("Purchase cancelled.")
                case .pending:
                    call.reject("Purchase is pending approval (Ask to Buy).")
                @unknown default:
                    call.reject("Unknown StoreKit purchase state.")
                }
            } catch {
                call.reject("App Store purchase failed: \(error.localizedDescription)")
            }
        }
    }

    @objc public func restore(_ call: CAPPluginCall) {
        Task {
            do {
                try await AppStore.sync()
                for await entitlement in Transaction.currentEntitlements {
                    if case .verified(let transaction) = entitlement {
                        call.resolve([
                            "signedTransactionInfo": entitlement.jwsRepresentation,
                            "productId": transaction.productID,
                            "transactionId": String(transaction.id),
                            "originalTransactionId": String(transaction.originalID)
                        ])
                        return
                    }
                }
                call.reject("No active App Store subscription found for this Apple Account.")
            } catch {
                call.reject("App Store restore failed: \(error.localizedDescription)")
            }
        }
    }
}

