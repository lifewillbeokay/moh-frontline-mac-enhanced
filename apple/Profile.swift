import Foundation

/// The scale is relative to the 640 × 448 game image. The Apple runtime takes
/// a nominal line count based on a 480-line output signal.
struct Picture: Equatable {
    let scale: Int
    let samples: Int
    var lines: Int { scale * 480 }
    var dimensions: String { "\(640 * scale) × \(448 * scale)" }

    init(classic: Bool, requested: Int, antialias: Bool) {
        scale = classic ? 1 : ((1...4).contains(requested) ? requested : 3)
        samples = classic || !antialias ? 1 : 4
    }
}

struct FrameSample {
    private var lastTime: TimeInterval?
    private var lastCount: UInt64 = 0

    mutating func observe(count: UInt64, now: TimeInterval) -> Double? {
        defer { lastCount = count; lastTime = now }
        guard let lastTime, now > lastTime, count >= lastCount else { return nil }
        return Double(count - lastCount) / (now - lastTime)
    }
}
