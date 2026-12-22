// avread <file> <audio track from 0> <start s> <seconds> <out.f32>
// Reads audio the way AVFoundation plays it (edit lists and priming applied), at the track's
// own rate, all channels interleaved as 32-bit floats. Prints "<channels> <rate>".
import AVFoundation
let a = CommandLine.arguments
let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]))
let sem = DispatchSemaphore(value: 0)
var track: AVAssetTrack?
var rate = 48000.0, channels = 2
Task {
  let all = try await asset.loadTracks(withMediaType: .audio)
  track = all[Int(a[2])!]
  if let d = try await track!.load(.formatDescriptions).first,
     let b = CMAudioFormatDescriptionGetStreamBasicDescription(d)?.pointee {
    rate = b.mSampleRate; channels = Int(b.mChannelsPerFrame)
  }
  sem.signal()
}
sem.wait()
let reader = try AVAssetReader(asset: asset)
reader.timeRange = CMTimeRange(start: CMTime(seconds: Double(a[3])!, preferredTimescale: 48000),
                               duration: CMTime(seconds: Double(a[4])!, preferredTimescale: 48000))
let out = AVAssetReaderTrackOutput(track: track!, outputSettings: [
  AVFormatIDKey: kAudioFormatLinearPCM, AVLinearPCMBitDepthKey: 32, AVLinearPCMIsFloatKey: true,
  AVLinearPCMIsNonInterleaved: false, AVLinearPCMIsBigEndianKey: false])
reader.add(out); reader.startReading()
FileManager.default.createFile(atPath: a[5], contents: nil)
let fh = FileHandle(forWritingAtPath: a[5])!
while let sb = out.copyNextSampleBuffer() {
  if let bb = CMSampleBufferGetDataBuffer(sb) {
    var len = 0; var ptr: UnsafeMutablePointer<Int8>?
    CMBlockBufferGetDataPointer(bb, atOffset: 0, lengthAtOffsetOut: nil, totalLengthOut: &len, dataPointerOut: &ptr)
    fh.write(Data(bytes: ptr!, count: len))
  }
}
if reader.status != .completed { print("failed:", reader.error?.localizedDescription ?? "?"); exit(1) }
print(channels, Int(rate))
