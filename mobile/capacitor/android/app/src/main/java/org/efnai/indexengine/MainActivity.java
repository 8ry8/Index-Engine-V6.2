package org.efnai.indexengine;

import android.content.ClipData;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import androidx.core.content.FileProvider;

import com.getcapacitor.BridgeActivity;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.Locale;

/**
 * Hosts the Index Engine V9.1.0.1 single-file SPA in a Capacitor WebView.
 *
 * Android's WebView ignores {@code <a download>} for blob: URLs, so the SPA's
 * {@code download()} helper looks for {@code window.EFNAINativeExport}. This class
 * exposes that object and routes every export (CSV ledger, JSONL, rename scripts,
 * encrypted backups, case-package ZIPs, QR SVG/PNG) through the Android share sheet
 * using a FileProvider content:// URI. Files are written only to the app's private
 * cache directory ({@code cache/shared/}, declared in res/xml/file_paths.xml) and are
 * never uploaded by the app itself.
 */
public class MainActivity extends BridgeActivity {
    static final String JS_INTERFACE_NAME = "EFNAINativeExport";

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(EfnaiPurchasesPlugin.class);
        super.onCreate(savedInstanceState);
        if (getBridge() != null && getBridge().getWebView() != null) {
            WebView webView = getBridge().getWebView();
            webView.addJavascriptInterface(new NativeExportBridge(), JS_INTERFACE_NAME);
        }
    }

    /** JavaScript-visible export bridge. Only {@code exportBase64} is exposed. */
    public final class NativeExportBridge {
        private static final int MAX_BYTES = 64 * 1024 * 1024;

        @JavascriptInterface
        public boolean exportBase64(String filename, String base64, String mimeType) {
            try {
                if (base64 == null || base64.length() > (MAX_BYTES / 3) * 4 + 8) {
                    return false;
                }
                final byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
                if (bytes.length > MAX_BYTES) {
                    return false;
                }
                final String safeName = sanitizeFilename(filename);
                final String safeMime = sanitizeMime(mimeType);
                final File dir = new File(getCacheDir(), "shared");
                if (!dir.exists() && !dir.mkdirs()) {
                    return false;
                }
                pruneOldFiles(dir);
                final File out = new File(dir, safeName);
                try (FileOutputStream stream = new FileOutputStream(out, false)) {
                    stream.write(bytes);
                    stream.flush();
                }
                final Uri uri = FileProvider.getUriForFile(
                        MainActivity.this, getPackageName() + ".fileprovider", out);
                runOnUiThread(() -> {
                    Intent send = new Intent(Intent.ACTION_SEND);
                    send.setType(safeMime);
                    send.putExtra(Intent.EXTRA_STREAM, uri);
                    send.putExtra(Intent.EXTRA_TITLE, safeName);
                    send.setClipData(ClipData.newRawUri(safeName, uri));
                    send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    Intent chooser = Intent.createChooser(send, "Save or share " + safeName);
                    chooser.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    startActivity(chooser);
                });
                return true;
            } catch (IOException | IllegalArgumentException | SecurityException error) {
                return false;
            }
        }
    }

    /** Strips path separators and control characters; keeps names short and non-hidden. */
    static String sanitizeFilename(String raw) {
        String name = raw == null ? "" : raw.trim();
        int slash = Math.max(name.lastIndexOf('/'), name.lastIndexOf('\\'));
        if (slash >= 0) {
            name = name.substring(slash + 1);
        }
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < name.length(); i++) {
            char c = name.charAt(i);
            if (c < 0x20 || c == 0x7F || c == ':' || c == '*' || c == '?' || c == '"' || c == '<' || c == '>' || c == '|') {
                out.append('_');
            } else {
                out.append(c);
            }
        }
        String cleaned = out.toString();
        while (cleaned.startsWith(".")) {
            cleaned = cleaned.substring(1);
        }
        if (cleaned.isEmpty()) {
            cleaned = "efnai-export.bin";
        }
        if (cleaned.length() > 180) {
            int dot = cleaned.lastIndexOf('.');
            String ext = dot > 0 && cleaned.length() - dot <= 12 ? cleaned.substring(dot) : "";
            cleaned = cleaned.substring(0, 180 - ext.length()) + ext;
        }
        return cleaned;
    }

    static String sanitizeMime(String raw) {
        String mime = raw == null ? "" : raw.split(";")[0].trim().toLowerCase(Locale.ROOT);
        if (!mime.matches("^[a-z0-9.+-]+/[a-z0-9.+-]+$")) {
            return "application/octet-stream";
        }
        return mime;
    }

    /** Removes exports older than one hour so legal exports do not accumulate on disk. */
    static void pruneOldFiles(File dir) {
        File[] files = dir.listFiles();
        if (files == null) {
            return;
        }
        long cutoff = System.currentTimeMillis() - 60L * 60L * 1000L;
        for (File file : files) {
            if (file.isFile() && file.lastModified() < cutoff) {
                //noinspection ResultOfMethodCallIgnored
                file.delete();
            }
        }
    }
}
