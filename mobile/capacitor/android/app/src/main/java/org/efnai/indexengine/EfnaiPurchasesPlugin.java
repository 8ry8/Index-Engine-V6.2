package org.efnai.indexengine;

import android.app.Activity;

import androidx.annotation.NonNull;

import com.android.billingclient.api.AcknowledgePurchaseParams;
import com.android.billingclient.api.BillingClient;
import com.android.billingclient.api.BillingClientStateListener;
import com.android.billingclient.api.BillingFlowParams;
import com.android.billingclient.api.BillingResult;
import com.android.billingclient.api.PendingPurchasesParams;
import com.android.billingclient.api.ProductDetails;
import com.android.billingclient.api.Purchase;
import com.android.billingclient.api.PurchasesUpdatedListener;
import com.android.billingclient.api.QueryProductDetailsParams;
import com.android.billingclient.api.QueryPurchasesParams;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import java.util.Collections;
import java.util.List;

/**
 * Google Play Billing v7 Capacitor plugin exposed as {@code Capacitor.Plugins.EfnaiPurchases}.
 *
 * Returns {@code { purchaseToken, productId }} to the SPA, which forwards the receipt to the
 * Firebase Cloud Function {@code verifyStorePurchase} for server-side Google Play Developer API
 * v2 entitlement verification.
 */
@CapacitorPlugin(name = "EfnaiPurchases")
public class EfnaiPurchasesPlugin extends Plugin implements PurchasesUpdatedListener {
    private BillingClient billingClient;
    private PluginCall pendingPurchaseCall;
    private String pendingProductId;

    private synchronized void ensureClient(final Runnable onReady, final PluginCall callToReject) {
        if (billingClient == null) {
            PendingPurchasesParams pendingParams = PendingPurchasesParams.newBuilder()
                    .enableOneTimeProducts()
                    .build();
            billingClient = BillingClient.newBuilder(getContext())
                    .setListener(this)
                    .enablePendingPurchases(pendingParams)
                    .build();
        }
        if (billingClient.isReady()) {
            onReady.run();
            return;
        }
        billingClient.startConnection(new BillingClientStateListener() {
            @Override
            public void onBillingSetupFinished(@NonNull BillingResult billingResult) {
                if (billingResult.getResponseCode() == BillingClient.BillingResponseCode.OK) {
                    onReady.run();
                } else if (callToReject != null) {
                    callToReject.reject("Google Play Billing unavailable: " + billingResult.getDebugMessage());
                }
            }

            @Override
            public void onBillingServiceDisconnected() {
                // Next purchase/restore call reconnects automatically.
            }
        });
    }

    @PluginMethod
    public void purchase(final PluginCall call) {
        final String productId = call.getString("productId");
        if (productId == null || productId.trim().isEmpty()) {
            call.reject("Missing productId.");
            return;
        }
        final Activity activity = getActivity();
        if (activity == null) {
            call.reject("Host activity unavailable.");
            return;
        }
        if (pendingPurchaseCall != null) {
            call.reject("Another purchase is already in progress.");
            return;
        }

        ensureClient(() -> {
            QueryProductDetailsParams.Product product = QueryProductDetailsParams.Product.newBuilder()
                    .setProductId(productId.trim())
                    .setProductType(BillingClient.ProductType.SUBS)
                    .build();
            QueryProductDetailsParams queryParams = QueryProductDetailsParams.newBuilder()
                    .setProductList(Collections.singletonList(product))
                    .build();

            billingClient.queryProductDetailsAsync(queryParams, (result, productDetailsList) -> {
                if (result.getResponseCode() != BillingClient.BillingResponseCode.OK
                        || productDetailsList == null
                        || productDetailsList.isEmpty()) {
                    call.reject("Subscription product '" + productId + "' not found in Google Play Console.");
                    return;
                }
                ProductDetails details = productDetailsList.get(0);
                List<ProductDetails.SubscriptionOfferDetails> offers = details.getSubscriptionOfferDetails();
                if (offers == null || offers.isEmpty()) {
                    call.reject("No active base plan or offer found for '" + productId + "'.");
                    return;
                }
                String offerToken = offers.get(0).getOfferToken();
                for (ProductDetails.SubscriptionOfferDetails offer : offers) {
                    if (offer.getOfferId() != null && !offer.getOfferId().isEmpty()) {
                        offerToken = offer.getOfferToken();
                        break;
                    }
                }
                BillingFlowParams.ProductDetailsParams pdParams = BillingFlowParams.ProductDetailsParams.newBuilder()
                        .setProductDetails(details)
                        .setOfferToken(offerToken)
                        .build();
                BillingFlowParams flowParams = BillingFlowParams.newBuilder()
                        .setProductDetailsParamsList(Collections.singletonList(pdParams))
                        .build();

                pendingPurchaseCall = call;
                pendingProductId = productId.trim();
                activity.runOnUiThread(() -> {
                    BillingResult launchRes = billingClient.launchBillingFlow(activity, flowParams);
                    if (launchRes.getResponseCode() != BillingClient.BillingResponseCode.OK) {
                        PluginCall failed = pendingPurchaseCall;
                        pendingPurchaseCall = null;
                        pendingProductId = null;
                        if (failed != null) {
                            failed.reject("Could not launch Play Billing flow: " + launchRes.getDebugMessage());
                        }
                    }
                });
            });
        }, call);
    }

    @PluginMethod
    public void restore(final PluginCall call) {
        ensureClient(() -> {
            QueryPurchasesParams params = QueryPurchasesParams.newBuilder()
                    .setProductType(BillingClient.ProductType.SUBS)
                    .build();
            billingClient.queryPurchasesAsync(params, (result, purchases) -> {
                if (result.getResponseCode() != BillingClient.BillingResponseCode.OK) {
                    call.reject("Failed to query Google Play subscriptions: " + result.getDebugMessage());
                    return;
                }
                for (Purchase purchase : purchases) {
                    if (purchase.getPurchaseState() == Purchase.PurchaseState.PURCHASED) {
                        acknowledgeAndResolve(purchase, call,
                                purchase.getProducts().isEmpty() ? "" : purchase.getProducts().get(0));
                        return;
                    }
                }
                call.reject("No active Google Play subscription found for this Google account.");
            });
        }, call);
    }

    @Override
    public void onPurchasesUpdated(@NonNull BillingResult billingResult, List<Purchase> purchases) {
        PluginCall activeCall = pendingPurchaseCall;
        String productId = pendingProductId;
        pendingPurchaseCall = null;
        pendingProductId = null;

        if (activeCall == null) {
            return;
        }
        int code = billingResult.getResponseCode();
        if (code == BillingClient.BillingResponseCode.USER_CANCELED) {
            activeCall.reject("Purchase canceled.");
            return;
        }
        if (code != BillingClient.BillingResponseCode.OK || purchases == null || purchases.isEmpty()) {
            activeCall.reject("Google Play purchase failed: " + billingResult.getDebugMessage());
            return;
        }
        Purchase latest = purchases.get(0);
        if (latest.getPurchaseState() != Purchase.PurchaseState.PURCHASED) {
            activeCall.reject("Google Play purchase is pending payment confirmation.");
            return;
        }
        String resolvedProduct = !latest.getProducts().isEmpty() ? latest.getProducts().get(0) : productId;
        acknowledgeAndResolve(latest, activeCall, resolvedProduct);
    }

    private void acknowledgeAndResolve(final Purchase purchase, final PluginCall call, final String productId) {
        final Runnable resolveReceipt = () -> {
            JSObject out = new JSObject();
            out.put("purchaseToken", purchase.getPurchaseToken());
            out.put("productId", productId);
            out.put("orderId", purchase.getOrderId());
            call.resolve(out);
        };
        if (purchase.isAcknowledged()) {
            resolveReceipt.run();
            return;
        }
        AcknowledgePurchaseParams ack = AcknowledgePurchaseParams.newBuilder()
                .setPurchaseToken(purchase.getPurchaseToken())
                .build();
        billingClient.acknowledgePurchase(ack, ackRes -> {
            if (ackRes.getResponseCode() == BillingClient.BillingResponseCode.OK) {
                resolveReceipt.run();
            } else {
                call.reject("Failed to acknowledge Google Play subscription: " + ackRes.getDebugMessage());
            }
        });
    }

    @Override
    protected void handleOnDestroy() {
        if (billingClient != null) {
            billingClient.endConnection();
            billingClient = null;
        }
        super.handleOnDestroy();
    }
}
