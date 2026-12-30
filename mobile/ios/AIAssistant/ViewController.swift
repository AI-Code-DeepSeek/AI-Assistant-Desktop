import UIKit
import WebKit

/// AI Assistant 移动端 iOS / iPadOS 客户端（v2.0.0）。
/// 电脑端运行完整的 AI Assistant 服务，本应用是轻量 WKWebView 外壳：
/// 首次填写电脑端 --lan 显示的局域网地址，之后自动进入；账号密码与数据隔离仍由电脑端负责。
final class ViewController: UIViewController, WKNavigationDelegate, WKUIDelegate, UITextFieldDelegate {
    private let defaultsKey = "server_url"
    private let defaultPort = 8765

    private let dark = UIColor(red: 0.027, green: 0.035, blue: 0.047, alpha: 1.0)
    private let surface = UIColor(red: 0.067, green: 0.086, blue: 0.114, alpha: 1.0)
    private let primaryText = UIColor(red: 0.863, green: 0.902, blue: 0.933, alpha: 1.0)
    private let secondaryText = UIColor(red: 0.541, green: 0.604, blue: 0.671, alpha: 1.0)
    private let mutedText = UIColor(red: 0.380, green: 0.443, blue: 0.510, alpha: 1.0)
    private let accent = UIColor(red: 0.561, green: 0.714, blue: 0.800, alpha: 1.0)
    private let stroke = UIColor(red: 0.169, green: 0.224, blue: 0.275, alpha: 1.0)

    private var webView: WKWebView!
    private let connectView = UIView()
    private let scrollView = UIScrollView()
    private let urlField = UITextField()
    private let statusLabel = UILabel()
    private let spinner = UIActivityIndicatorView(style: .medium)
    private let loadingView = UIView()

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = dark
        setupWebView()
        setupConnectView()
        setupLoadingView()
        registerKeyboardObservers()

        if let saved = UserDefaults.standard.string(forKey: defaultsKey), !saved.isEmpty {
            urlField.text = saved
            loadServer(saved)
        } else {
            showConnect(error: nil)
        }
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    // MARK: - WebView

    private func setupWebView() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        config.allowsInlineMediaPlayback = true
        webView = WKWebView(frame: .zero, configuration: config)
        webView.translatesAutoresizingMaskIntoConstraints = false
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = true
        webView.isOpaque = false
        webView.backgroundColor = dark
        webView.scrollView.backgroundColor = dark
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        webView.scrollView.keyboardDismissMode = .interactive
        view.addSubview(webView)
        NSLayoutConstraint.activate([
            webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            webView.topAnchor.constraint(equalTo: view.topAnchor),
            webView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
        ])
    }

    private func setupLoadingView() {
        loadingView.translatesAutoresizingMaskIntoConstraints = false
        loadingView.backgroundColor = dark
        loadingView.isHidden = true
        spinner.translatesAutoresizingMaskIntoConstraints = false
        spinner.color = accent
        loadingView.addSubview(spinner)
        view.addSubview(loadingView)
        NSLayoutConstraint.activate([
            loadingView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            loadingView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            loadingView.topAnchor.constraint(equalTo: view.topAnchor),
            loadingView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            spinner.centerXAnchor.constraint(equalTo: loadingView.centerXAnchor),
            spinner.centerYAnchor.constraint(equalTo: loadingView.centerYAnchor),
        ])
    }

    // MARK: - Connect UI

    private func setupConnectView() {
        connectView.translatesAutoresizingMaskIntoConstraints = false
        connectView.backgroundColor = dark
        view.addSubview(connectView)
        NSLayoutConstraint.activate([
            connectView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            connectView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            connectView.topAnchor.constraint(equalTo: view.topAnchor),
            connectView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
        ])

        scrollView.translatesAutoresizingMaskIntoConstraints = false
        scrollView.alwaysBounceVertical = true
        scrollView.keyboardDismissMode = .interactive
        scrollView.showsVerticalScrollIndicator = false
        connectView.addSubview(scrollView)
        NSLayoutConstraint.activate([
            scrollView.leadingAnchor.constraint(equalTo: connectView.leadingAnchor),
            scrollView.trailingAnchor.constraint(equalTo: connectView.trailingAnchor),
            scrollView.topAnchor.constraint(equalTo: connectView.topAnchor),
            scrollView.bottomAnchor.constraint(equalTo: connectView.bottomAnchor),
        ])

        let stack = UIStackView()
        stack.translatesAutoresizingMaskIntoConstraints = false
        stack.axis = .vertical
        stack.alignment = .fill
        stack.spacing = 0
        scrollView.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.leadingAnchor, constant: 28),
            stack.trailingAnchor.constraint(equalTo: scrollView.contentLayoutGuide.trailingAnchor, constant: -28),
            stack.topAnchor.constraint(equalTo: scrollView.contentLayoutGuide.topAnchor, constant: 104),
            stack.bottomAnchor.constraint(equalTo: scrollView.contentLayoutGuide.bottomAnchor, constant: -40),
            stack.widthAnchor.constraint(equalTo: scrollView.frameLayoutGuide.widthAnchor, constant: -56),
        ])

        let title = UILabel()
        title.text = "AI Assistant"
        title.font = UIFont.systemFont(ofSize: 30, weight: .semibold)
        title.textColor = primaryText
        title.textAlignment = .center
        title.adjustsFontSizeToFitWidth = true
        title.minimumScaleFactor = 0.8

        let subtitle = UILabel()
        subtitle.text = "连接运行 AI Assistant 的电脑"
        subtitle.font = UIFont.systemFont(ofSize: 14, weight: .regular)
        subtitle.textColor = secondaryText
        subtitle.textAlignment = .center
        subtitle.numberOfLines = 0

        urlField.translatesAutoresizingMaskIntoConstraints = false
        urlField.backgroundColor = surface
        urlField.textColor = primaryText
        urlField.tintColor = accent
        urlField.font = UIFont.systemFont(ofSize: 15, weight: .regular)
        urlField.borderStyle = .none
        urlField.layer.cornerRadius = 14
        urlField.layer.borderWidth = 1
        urlField.layer.borderColor = stroke.cgColor
        urlField.layer.masksToBounds = true
        urlField.autocapitalizationType = .none
        urlField.autocorrectionType = .no
        urlField.keyboardType = .URL
        urlField.returnKeyType = .go
        urlField.clearButtonMode = .whileEditing
        urlField.textContentType = .URL
        urlField.delegate = self
        urlField.attributedPlaceholder = NSAttributedString(
            string: "http://192.168.1.10:8765",
            attributes: [.foregroundColor: mutedText]
        )
        let padding = UIView(frame: CGRect(x: 0, y: 0, width: 15, height: 1))
        urlField.leftView = padding
        urlField.leftViewMode = .always
        urlField.rightView = UIView(frame: CGRect(x: 0, y: 0, width: 9, height: 1))
        urlField.rightViewMode = .always
        urlField.heightAnchor.constraint(equalToConstant: 52).isActive = true

        let button = UIButton(type: .system)
        button.translatesAutoresizingMaskIntoConstraints = false
        button.setTitle("连接", for: .normal)
        button.setTitleColor(primaryText, for: .normal)
        button.titleLabel?.font = UIFont.systemFont(ofSize: 16, weight: .medium)
        button.backgroundColor = UIColor(red: 0.094, green: 0.133, blue: 0.176, alpha: 1.0)
        button.layer.cornerRadius = 14
        button.layer.borderWidth = 1
        button.layer.borderColor = stroke.cgColor
        button.heightAnchor.constraint(equalToConstant: 52).isActive = true
        button.addTarget(self, action: #selector(connectTapped), for: .touchUpInside)
        button.addTarget(self, action: #selector(buttonDown(_:)), for: [.touchDown, .touchDragEnter])
        button.addTarget(self, action: #selector(buttonUp(_:)), for: [.touchUpInside, .touchUpOutside, .touchCancel, .touchDragExit])

        statusLabel.font = UIFont.systemFont(ofSize: 13, weight: .regular)
        statusLabel.textColor = accent
        statusLabel.textAlignment = .center
        statusLabel.numberOfLines = 0
        statusLabel.isHidden = true

        let help = UILabel()
        help.text = "在电脑端用 --lan 启动 AI Assistant 后，输入电脑屏幕上显示的局域网地址。连接后仍需输入该电脑系统账号对应的 AI Assistant 密码。"
        help.font = UIFont.systemFont(ofSize: 12.5, weight: .regular)
        help.textColor = mutedText
        help.textAlignment = .center
        help.numberOfLines = 0

        stack.addArrangedSubview(title)
        stack.setCustomSpacing(10, after: title)
        stack.addArrangedSubview(subtitle)
        stack.setCustomSpacing(36, after: subtitle)
        stack.addArrangedSubview(urlField)
        stack.setCustomSpacing(14, after: urlField)
        stack.addArrangedSubview(button)
        stack.setCustomSpacing(18, after: button)
        stack.addArrangedSubview(statusLabel)
        stack.setCustomSpacing(26, after: statusLabel)
        stack.addArrangedSubview(help)

        let tap = UITapGestureRecognizer(target: self, action: #selector(dismissKeyboard))
        tap.cancelsTouchesInView = false
        scrollView.addGestureRecognizer(tap)
    }

    @objc private func buttonDown(_ sender: UIButton) {
        UIView.animate(withDuration: 0.12) {
            sender.backgroundColor = UIColor(red: 0.149, green: 0.216, blue: 0.275, alpha: 1.0)
        }
    }

    @objc private func buttonUp(_ sender: UIButton) {
        UIView.animate(withDuration: 0.2) {
            sender.backgroundColor = UIColor(red: 0.094, green: 0.133, blue: 0.176, alpha: 1.0)
        }
    }

    @objc private func dismissKeyboard() {
        if !connectView.isHidden {
            view.endEditing(true)
        }
    }

    @objc private func connectTapped() {
        view.endEditing(true)
        guard let url = normalizeUrl(urlField.text ?? "") else {
            showStatus("请输入有效的地址，例如 http://192.168.1.10:8765")
            return
        }
        urlField.text = url
        UserDefaults.standard.set(url, forKey: defaultsKey)
        loadServer(url)
    }

    func textFieldShouldReturn(_ textField: UITextField) -> Bool {
        connectTapped()
        return true
    }

    /// 规范化用户输入的地址；无效时返回 nil。
    func normalizeUrl(_ input: String) -> String? {
        var raw = input.trimmingCharacters(in: .whitespacesAndNewlines)
        if raw.isEmpty { return nil }
        let lower = raw.lowercased()
        if !lower.hasPrefix("http://") && !lower.hasPrefix("https://") {
            raw = "http://" + raw
        }
        guard var comp = URLComponents(string: raw),
              let host = comp.host, !host.trimmingCharacters(in: .whitespaces).isEmpty else {
            return nil
        }
        if comp.scheme?.lowercased() == "http", comp.port == nil {
            comp.port = defaultPort
        }
        guard let url = comp.url else { return nil }
        return url.absoluteString
    }

    private func loadServer(_ urlString: String) {
        guard let url = URL(string: urlString) else {
            showConnect(error: "地址无效")
            return
        }
        connectView.isHidden = true
        webView.isHidden = false
        loadingView.isHidden = false
        spinner.startAnimating()
        webView.load(URLRequest(url: url))
    }

    private func showConnect(error: String?) {
        loadingView.isHidden = true
        spinner.stopAnimating()
        webView.isHidden = true
        connectView.isHidden = false
        showStatus(error ?? "")
    }

    private func showStatus(_ message: String) {
        statusLabel.text = message
        statusLabel.isHidden = message.isEmpty
    }

    // MARK: - WKNavigationDelegate

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        if !loadingView.isHidden {
            spinner.startAnimating()
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        loadingView.isHidden = true
        spinner.stopAnimating()
        connectView.isHidden = true
        webView.isHidden = false
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        handleLoadFailure(error)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        handleLoadFailure(error)
    }

    private func handleLoadFailure(_ error: Error) {
        let ns = error as NSError
        // 取消或 WebKit 进程终止等非网络错误不强制回到连接页
        if ns.domain == NSURLErrorDomain && ns.code == NSURLErrorCancelled { return }
        showConnect(error: "无法连接。请确认电脑与手机在同一局域网、电脑端已用 --lan 启动，且地址与端口正确。\n（\(error.localizedDescription)）")
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        guard let url = navigationAction.request.url else {
            decisionHandler(.allow)
            return
        }
        let scheme = url.scheme?.lowercased() ?? ""
        if scheme == "http" || scheme == "https" {
            if navigationAction.targetFrame == nil {
                webView.load(navigationAction.request)
                decisionHandler(.cancel)
            } else {
                decisionHandler(.allow)
            }
            return
        }
        UIApplication.shared.open(url, options: [:], completionHandler: nil)
        decisionHandler(.cancel)
    }

    // MARK: - WKUIDelegate

    func webView(
        _ webView: WKWebView,
        runJavaScriptAlertPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping () -> Void
    ) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "好", style: .default) { _ in completionHandler() })
        present(alert, animated: true)
    }

    func webView(
        _ webView: WKWebView,
        runJavaScriptConfirmPanelWithMessage message: String,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping (Bool) -> Void
    ) {
        let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "取消", style: .cancel) { _ in completionHandler(false) })
        alert.addAction(UIAlertAction(title: "好", style: .default) { _ in completionHandler(true) })
        present(alert, animated: true)
    }

    // MARK: - Keyboard

    private func registerKeyboardObservers() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(keyboardFrameChanged(_:)),
            name: UIResponder.keyboardWillChangeFrameNotification,
            object: nil
        )
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(keyboardWillHide(_:)),
            name: UIResponder.keyboardWillHideNotification,
            object: nil
        )
    }

    @objc private func keyboardFrameChanged(_ note: Notification) {
        guard let frame = (note.userInfo?[UIResponder.keyboardFrameEndUserInfoKey] as? NSValue)?.cgRectValue else { return }
        let converted = view.convert(frame, from: nil)
        let overlap = max(0, view.bounds.height - converted.origin.y)
        scrollView.contentInset.bottom = overlap
        scrollView.verticalScrollIndicatorInsets.bottom = overlap
    }

    @objc private func keyboardWillHide(_ note: Notification) {
        scrollView.contentInset.bottom = 0
        scrollView.verticalScrollIndicatorInsets.bottom = 0
    }
}
