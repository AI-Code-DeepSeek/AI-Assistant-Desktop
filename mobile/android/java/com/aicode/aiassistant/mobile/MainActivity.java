package com.aicode.aiassistant.mobile;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ProgressBar;
import android.widget.TextView;

/**
 * AI Assistant 移动端 Android 客户端（v2.0.0）。
 *
 * 设计：电脑端运行完整的 AI Assistant 服务，本应用是一个轻量 WebView 外壳；
 * 首次启动填写电脑端 --lan 显示的局域网地址，后续自动进入；登录密码与账号隔离仍由电脑端负责。
 */
public class MainActivity extends Activity {
    private static final String PREFS = "ai_assistant_mobile";
    private static final String KEY_URL = "server_url";
    private static final int FILE_REQUEST = 1001;
    private static final int DEFAULT_PORT = 8765;

    private WebView webView;
    private EditText urlInput;
    private TextView statusText;
    private View connectPanel;
    private ProgressBar progressBar;
    private SharedPreferences prefs;
    private ValueCallback<Uri[]> filePathCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.parseColor("#07090C"));
        getWindow().setNavigationBarColor(Color.parseColor("#07090C"));
        setContentView(R.layout.activity_main);

        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        webView = findViewById(R.id.webview);
        progressBar = findViewById(R.id.progress);
        connectPanel = findViewById(R.id.connect_panel);
        urlInput = findViewById(R.id.url_input);
        statusText = findViewById(R.id.status_text);
        Button connectButton = findViewById(R.id.connect_button);

        configureWebView();

        connectButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                connectFromInput();
            }
        });
        urlInput.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override
            public boolean onEditorAction(TextView v, int actionId, KeyEvent event) {
                boolean enter = event != null && event.getKeyCode() == KeyEvent.KEYCODE_ENTER && event.getAction() == KeyEvent.ACTION_DOWN;
                if (actionId == EditorInfo.IME_ACTION_GO || actionId == EditorInfo.IME_ACTION_DONE || enter) {
                    connectFromInput();
                    return true;
                }
                return false;
            }
        });

        String saved = prefs.getString(KEY_URL, "");
        if (!TextUtils.isEmpty(saved)) {
            urlInput.setText(saved);
            urlInput.setSelection(saved.length());
            loadServer(saved);
        } else {
            showConnect(null);
        }
    }

    private void configureWebView() {
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setUserAgentString(s.getUserAgentString() + " AIAssistantMobile/2.0.0");
        webView.setBackgroundColor(Color.parseColor("#07090C"));
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase();
                if ("http".equals(scheme) || "https".equals(scheme)) {
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (ActivityNotFoundException ignored) {
                }
                return true;
            }

            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                progressBar.setVisibility(View.VISIBLE);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                progressBar.setVisibility(View.GONE);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request != null && request.isForMainFrame()) {
                    progressBar.setVisibility(View.GONE);
                    showConnect(getString(R.string.connect_failed));
                }
            }
        });
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progressBar.setVisibility(newProgress >= 100 ? View.GONE : View.VISIBLE);
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                Intent intent;
                try {
                    intent = params.createIntent();
                } catch (Exception e) {
                    intent = null;
                }
                if (intent == null) {
                    intent = new Intent(Intent.ACTION_GET_CONTENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                }
                try {
                    startActivityForResult(Intent.createChooser(intent, getString(R.string.chooser_title)), FILE_REQUEST);
                } catch (Exception e) {
                    filePathCallback = null;
                    callback.onReceiveValue(null);
                    return false;
                }
                return true;
            }
        });
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, false);
    }

    private void connectFromInput() {
        String url = normalizeUrl(urlInput.getText() == null ? "" : urlInput.getText().toString());
        if (url == null) {
            showStatus(getString(R.string.invalid_url));
            return;
        }
        urlInput.setText(url);
        urlInput.setSelection(url.length());
        prefs.edit().putString(KEY_URL, url).apply();
        hideKeyboard();
        loadServer(url);
    }

    /** 规范化用户输入的地址；无效时返回 null。 */
    static String normalizeUrl(String input) {
        String raw = input == null ? "" : input.trim();
        if (raw.isEmpty()) return null;
        if (!raw.startsWith("http://") && !raw.startsWith("https://")) {
            raw = "http://" + raw;
        }
        Uri uri;
        try {
            uri = Uri.parse(raw);
        } catch (Exception e) {
            return null;
        }
        String host = uri.getHost();
        if (host == null || host.trim().isEmpty()) return null;
        Uri.Builder b = uri.buildUpon();
        String authority = uri.getEncodedAuthority();
        if ("http".equalsIgnoreCase(uri.getScheme()) && uri.getPort() == -1
                && authority != null && !authority.isEmpty()) {
            b.encodedAuthority(authority + ":" + DEFAULT_PORT);
        }
        return b.build().toString();
    }

    private void loadServer(String url) {
        statusText.setVisibility(View.GONE);
        connectPanel.setVisibility(View.GONE);
        webView.setVisibility(View.VISIBLE);
        progressBar.setVisibility(View.VISIBLE);
        webView.loadUrl(url);
    }

    private void showConnect(String message) {
        webView.setVisibility(View.GONE);
        connectPanel.setVisibility(View.VISIBLE);
        progressBar.setVisibility(View.GONE);
        if (message != null && !message.isEmpty()) {
            showStatus(message);
        } else {
            statusText.setVisibility(View.GONE);
        }
    }

    private void showStatus(String message) {
        statusText.setText(message);
        statusText.setVisibility(View.VISIBLE);
    }

    private void hideKeyboard() {
        try {
            InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
            if (imm != null) imm.hideSoftInputFromWindow(urlInput.getWindowToken(), 0);
            urlInput.clearFocus();
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onBackPressed() {
        if (webView.getVisibility() == View.VISIBLE) {
            if (webView.canGoBack()) {
                webView.goBack();
            } else {
                showConnect(null);
            }
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_REQUEST) {
            if (filePathCallback != null) {
                Uri[] results = null;
                if (resultCode == RESULT_OK && data != null) {
                    ClipData clip = data.getClipData();
                    if (clip != null && clip.getItemCount() > 0) {
                        results = new Uri[clip.getItemCount()];
                        for (int i = 0; i < clip.getItemCount(); i++) {
                            results[i] = clip.getItemAt(i).getUri();
                        }
                    } else if (data.getData() != null) {
                        results = new Uri[]{data.getData()};
                    }
                }
                filePathCallback.onReceiveValue(results);
                filePathCallback = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    protected void onDestroy() {
        if (filePathCallback != null) {
            filePathCallback.onReceiveValue(null);
            filePathCallback = null;
        }
        if (webView != null) {
            webView.stopLoading();
            webView.destroy();
        }
        super.onDestroy();
    }
}
