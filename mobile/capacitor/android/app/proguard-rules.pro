# Add project specific ProGuard rules here.
# You can control the set of applied configuration files using the
# proguardFiles setting in build.gradle.
#
# For more details, see
#   http://developer.android.com/guide/developing/tools/proguard.html

# If your project uses WebView with JS, uncomment the following
# and specify the fully qualified class name to the JavaScript interface
# class:
#-keepclassmembers class fqcn.of.javascript.interface.for.webview {
#   public *;
#}

# Uncomment this to preserve the line number information for
# debugging stack traces.
#-keepattributes SourceFile,LineNumberTable

# If you keep the line number information, uncomment this to
# hide the original source file name.
#-renamesourcefileattribute SourceFile

# ── Index Engine V9.1.0.1 native export bridge (window.EFNAINativeExport) ──
# R8 must not rename or remove the JavaScript-visible bridge, or release builds
# would silently lose Android export/share support.
-keepattributes JavascriptInterface
-keep class org.efnai.indexengine.MainActivity$NativeExportBridge { *; }
-keepclassmembers class org.efnai.indexengine.MainActivity$NativeExportBridge {
    @android.webkit.JavascriptInterface <methods>;
}
-keep class org.efnai.indexengine.EfnaiPurchasesPlugin { *; }
-keepattributes SourceFile,LineNumberTable
-renamesourcefileattribute SourceFile
