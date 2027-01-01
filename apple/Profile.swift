import Foundation

extension UserDefaults {
    // Keep the old Classic preference domain and card when using one bundle.
    static var frontline: UserDefaults {
        guard Profile.classic else { return .standard }
        return UserDefaults(suiteName: "io.github.lifewillbeokay.FrontlineClassic")!
    }
}

enum Profile {
    static let classic = CommandLine.arguments.dropFirst().contains("--classic")
    static let edition = classic ? "Classic" : "Enhanced"
    static let title = "Frontline " + edition

    // Opening a custom card can block for a macOS privacy prompt. Do this
    // before starting the game clock, while the interrupt queue is idle.
    static func prepareCard(_ path: String?) throws {
        guard let path, !path.isEmpty else { return } // No card inserted.
        let manager = FileManager.default
        if !manager.fileExists(atPath: path) {
            try manager.createDirectory(atPath: path, withIntermediateDirectories: false)
        }
        // An existing directory can still require consent to enumerate.
        _ = try manager.contentsOfDirectory(atPath: path)
    }
}

/// Choices stay stable across launches and changes to their order in Settings.
enum CampaignAspect: String, CaseIterable {
    case original = "4:3"
    case laptop = "16:10"
    case wide = "16:9"
    case ultrawide = "21:9"

    var ratio: Float {
        switch self {
        case .original: return 0  // Use the original video path.
        case .laptop: return 16.0 / 10
        case .wide: return 16.0 / 9
        case .ultrawide: return 21.0 / 9
        }
    }

    // GX aligns the 448-line image to whole groups of 16 horizontal pixels.
    var bufferWidth: Int {
        self == .original ? 640 : Int((ratio * 448 / 16).rounded()) * 16
    }
}

/// The scale is relative to the 640 × 448 game image. The Apple runtime takes
/// a nominal line count based on a 480-line output signal.
struct Picture: Equatable {
    let scale: Int
    let samples: Int
    let aspect: CampaignAspect
    let centeredHUD: Bool
    static let filters = [1, 2, 4, 8, 16]
    let anisotropy: Int
    let metalMeshes: Bool
    let persistentBodies: Bool
    var lines: Int { scale * 480 }
    var dimensions: String { "\(aspect.bufferWidth * scale) × \(448 * scale)" }

    init(classic: Bool, requested: Int, antialias: Bool,
         aspect: CampaignAspect = .original, centerHUD: Bool = false,
         accelerate: Bool = true, filter: Int = 1, bodies: Bool = false) {
        anisotropy = !classic && Self.filters.contains(filter) ? filter : 1
        metalMeshes = !classic && accelerate
        persistentBodies = metalMeshes && bodies
        self.aspect = classic ? .original : aspect
        centeredHUD = self.aspect != .original && centerHUD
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

// A level can finish loading under Settings. Wait until it is playable,
// and send at most one pause action during each visit to the panel.
struct SettingsPause {
    private var requested = false

    mutating func reset() { requested = false }

    mutating func request(visible: Bool, playing: Bool) -> Bool {
        guard visible, playing, !requested else { return false }
        requested = true
        return true
    }
}
