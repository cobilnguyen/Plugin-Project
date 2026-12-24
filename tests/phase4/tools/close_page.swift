// Test tool only: open a page in WebKit, reload it, then leave it, to check the review page tells
// the server it closed (tests/phase4/test_auto_stop.py builds and runs it).
// Build: swiftc -O tests/phase4/tools/close_page.swift -o <scratch>/close_page
// Use: <scratch>/close_page http://localhost:PORT   (prints each step: loaded 0 s, reload 2 s, leave 6 s, exit 10 s)
import AppKit
import WebKit

let app = NSApplication.shared
let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1000, height: 700))
let win = NSWindow(contentRect: web.frame, styleMask: [.borderless], backing: .buffered, defer: false)
win.contentView = web
web.load(URLRequest(url: URL(string: CommandLine.arguments[1])!))
print("loaded"); fflush(stdout)
DispatchQueue.main.asyncAfter(deadline: .now() + 2) { web.reload(); print("reload"); fflush(stdout) }
DispatchQueue.main.asyncAfter(deadline: .now() + 6) {
  web.load(URLRequest(url: URL(string: "about:blank")!)); print("leave"); fflush(stdout)
}
DispatchQueue.main.asyncAfter(deadline: .now() + 10) { print("exit"); exit(0) }
app.run()
