// Compiles a Metal source file with the system's runtime compiler (no Xcode needed).
// Usage: metal_compile FILE.metal   -> prints "ok" or the compiler errors, exit 1 on failure.
import Foundation
import Metal

let path = CommandLine.arguments[1]
let source = try! String(contentsOfFile: path, encoding: .utf8)
guard let device = MTLCreateSystemDefaultDevice() else { print("no Metal device"); exit(2) }
do {
    _ = try device.makeLibrary(source: source, options: nil)
    print("ok")
} catch {
    print(error.localizedDescription)
    exit(1)
}
