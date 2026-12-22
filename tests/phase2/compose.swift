// compose <video> <start s> <seconds> <extra audio> <out.mov>
// A test clip: a slice of the video and its audio, plus the extra audio as a second track.
import AVFoundation
let a = CommandLine.arguments
let src = AVURLAsset(url: URL(fileURLWithPath: a[1])), extra = AVURLAsset(url: URL(fileURLWithPath: a[4]))
let dur = CMTime(seconds: Double(a[3])!, preferredTimescale: 48000)
let range = CMTimeRange(start: CMTime(seconds: Double(a[2])!, preferredTimescale: 48000), duration: dur)
let sem = DispatchSemaphore(value: 0)
Task {
  do {
    let comp = AVMutableComposition()
    let v = try await src.loadTracks(withMediaType: .video)[0], au = try await src.loadTracks(withMediaType: .audio)[0]
    let x = try await extra.loadTracks(withMediaType: .audio)[0]
    try comp.addMutableTrack(withMediaType: .video, preferredTrackID: 1)!.insertTimeRange(range, of: v, at: .zero)
    try comp.addMutableTrack(withMediaType: .audio, preferredTrackID: 2)!.insertTimeRange(range, of: au, at: .zero)
    try comp.addMutableTrack(withMediaType: .audio, preferredTrackID: 3)!.insertTimeRange(CMTimeRange(start: .zero, duration: dur), of: x, at: .zero)
    let ex = AVAssetExportSession(asset: comp, presetName: AVAssetExportPresetPassthrough)!
    try? FileManager.default.removeItem(atPath: a[5])
    try await ex.export(to: URL(fileURLWithPath: a[5]), as: .mov)
  } catch { print("failed:", error); exit(1) }
  sem.signal()
}
sem.wait()
