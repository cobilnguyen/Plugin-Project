// Test tool only: render a page in WebKit and save a PNG, to check the review page's look.
// Build: swiftc -O tests/phase4/tools/shot.swift -o <scratch>/shot
// Use: <scratch>/shot http://localhost:PORT out.png [width] [height] [dark]   (serve a scratch copy with --review --port)
import AppKit
import WebKit
// shot <url> <out.png> [width] [height] [dark]: render a page in WebKit and save a PNG.
let a = CommandLine.arguments
let w = CGFloat(Double(a.count > 3 ? a[3] : "1280")!), h = CGFloat(Double(a.count > 4 ? a[4] : "1600")!)
let app = NSApplication.shared
app.appearance = NSAppearance(named: a.count > 5 ? .darkAqua : .aqua)
let web = WKWebView(frame: NSRect(x: 0, y: 0, width: w, height: h))
let win = NSWindow(contentRect: web.frame, styleMask: [.borderless], backing: .buffered, defer: false)
win.contentView = web
web.load(URLRequest(url: URL(string: a[1])!))
DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
  web.takeSnapshot(with: nil) { img, err in
    guard let img = img, let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
          let png = rep.representation(using: .png, properties: [:]) else { print("failed", err as Any); exit(1) }
    try! png.write(to: URL(fileURLWithPath: a[2])); exit(0)
  }
}
app.run()
