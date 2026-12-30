import AppKit
import SwiftUI

enum Profile {
    static let classic = Bundle.main.bundleIdentifier?.hasSuffix(".FrontlineClassic") == true
    static let edition = classic ? "Classic" : "Enhanced"
    static let title = "Frontline " + edition
    static let scaleKey = "internalScale"
    static let aspectKey = "campaignAspect"
    static let hudKey = "centerHUD"
    static let bodiesKey = "persistentBodies"
    static let meshKey = "metalMeshes"
    static let filterKey = "anisotropy"
    static let aaKey = "multisampling"
    static let fpsKey = "showFrameRate"

    static var installedDisc: String? {
        guard let key = Bundle.main.object(forInfoDictionaryKey: "PreparedDisc") as? String,
              let support = FileManager.default.urls(for: .applicationSupportDirectory,
                                                      in: .userDomainMask).first else { return nil }
        return support.appendingPathComponent("Frontline Mac/Discs").appendingPathComponent(key).path
    }

    static func updateLook() {
        let d = UserDefaults.standard
        func value(_ key: String) -> Float {
            d.object(forKey: key) == nil ? 1 : d.float(forKey: key)
        }
        EnhancedSetLook(value("aimGain"), value("scopeGain"))
    }

    static func apply() {
        let defaults = UserDefaults.standard
        let picture = Picture(classic: classic, requested: defaults.integer(forKey: scaleKey),
                              antialias: defaults.bool(forKey: aaKey),
                              aspect: CampaignAspect(rawValue: defaults.string(forKey: aspectKey) ?? "") ?? .original,
                              centerHUD: defaults.bool(forKey: hudKey),
                              accelerate: defaults.object(forKey: meshKey) as? Bool ?? true,
                              filter: defaults.integer(forKey: filterKey),
                              bodies: defaults.bool(forKey: bodiesKey))
        if !classic { updateLook() }
        EnhancedConfigure(!classic, Int32(picture.anisotropy))
        FrontlineSetGameMode(Int32(FrontlineModeClassic))
        FrontlineSetRenderLines(Int32(picture.lines))
        FrontlineSetMsaa(Int32(picture.samples))
        FrontlineSetWidescreen(picture.aspect.ratio)
        EnhancedSetCenteredHud(picture.centeredHUD)
        FrontlineSetHighFrameRate(false)
        FrontlineSetDrawDistance(1)
        FrontlineSetPictureSize(1)
        FrontlineSetModernRenderer(picture.metalMeshes)
        EnhancedSetBodies(picture.persistentBodies)
        FrontlineSetUnfairAI(false)
        FrontlineSetFullAutoSpringfield(false)
        FrontlineSetFieldOfView(70)
    }
}

struct FrontlineCommands: Commands {
    @AppStorage(Profile.fpsKey) private var showFPS = false
    @Environment(\.openSettings) private var openSettings

    var body: some Commands {
        CommandMenu("Game") {
            Button("Controls…") { openSettings() }
                .keyboardShortcut(KeyEquivalent("\u{F704}"), modifiers: []) // F1
            Toggle("Show FPS and frame time", isOn: $showFPS)
                .keyboardShortcut(KeyEquivalent("\u{F70C}"), modifiers: []) // F9
        }
    }
}

struct FrameMeter: View {
    @AppStorage(Profile.fpsKey) private var enabled = false
    @State private var sample = FrameSample()
    @State private var rate: Double?

    var body: some View {
        if enabled {
            Text(rate.map { fps in
                fps > 0 ? String(format: "%.1f FPS   %.1f ms", fps, 1000 / fps) : "0 FPS   — ms"
            } ?? "— FPS   — ms")
            .font(.system(size: 13, weight: .semibold, design: .monospaced))
            .foregroundStyle(.white)
            .padding(.horizontal, 10).padding(.vertical, 6)
            .background(.black.opacity(0.75), in: RoundedRectangle(cornerRadius: 6))
            .padding(14)
            .allowsHitTesting(false)
            .task {
                sample = FrameSample()
                while !Task.isCancelled {
                    rate = sample.observe(count: EnhancedFrameCount(), now: ProcessInfo.processInfo.systemUptime)
                    try? await Task.sleep(for: .milliseconds(500))
                }
            }
        }
    }
}

// An abstract coastline, drawn locally. No disc textures are needed to open setup.
private struct Chart: View {
    var body: some View {
        Canvas { context, size in
            let w = size.width, h = size.height
            var grid = Path()
            for x in stride(from: CGFloat(0), through: w, by: 36) {
                grid.move(to: CGPoint(x: x, y: 0))
                grid.addLine(to: CGPoint(x: x, y: h))
            }
            for y in stride(from: CGFloat(0), through: h, by: 36) {
                grid.move(to: CGPoint(x: 0, y: y))
                grid.addLine(to: CGPoint(x: w, y: y))
            }
            context.stroke(grid, with: .color(.white.opacity(0.07)), lineWidth: 0.5)
            for level in -10...18 {
                let offset = CGFloat(level)
                var path = Path()
                for y in stride(from: CGFloat(0), through: h + 3, by: 3) {
                    let v = y / h
                    let bend = sin(9 * v + offset * 0.055) * 26 + sin(21 * v + offset * 0.1) * 7
                    let pt = CGPoint(x: w * (0.92 - v * 0.36) + bend + offset * 10, y: y)
                    if y == 0 { path.move(to: pt) } else { path.addLine(to: pt) }
                }
                context.stroke(path, with: .color(Color(red: 0.7, green: 0.83, blue: 0.7)
                    .opacity(level == 0 ? 0.8 : (level < 0 ? 0.1 : 0.28))), lineWidth: level == 0 ? 2 : 0.8)
            }
        }
        .background(LinearGradient(colors: [Color(red: 0.08, green: 0.14, blue: 0.16),
                                              Color(red: 0.18, green: 0.27, blue: 0.24)],
                                   startPoint: .leading, endPoint: .trailing))
        .accessibilityHidden(true)
    }
}

struct SetupView: View {
    let play: () -> Void
    @AppStorage(Profile.scaleKey) private var scale = 3
    @AppStorage(Profile.aspectKey) private var aspect: CampaignAspect = .original
    @AppStorage(Profile.hudKey) private var centered = false
    @AppStorage(Profile.bodiesKey) private var bodies = false
    @AppStorage(Profile.meshKey) private var accelerate = true
    @AppStorage(Profile.filterKey) private var filter = 1
    @AppStorage(Profile.aaKey) private var aa = false
    @AppStorage(Profile.fpsKey) private var fps = false
    @Environment(\.openSettings) private var openSettings
    @State private var disc = Disc.current()

    private var picture: Picture {
        Picture(classic: Profile.classic, requested: scale, antialias: aa,
                aspect: aspect, centerHUD: centered, accelerate: accelerate, filter: filter, bodies: bodies)
    }

    var body: some View {
        VStack(spacing: 0) {
            ZStack(alignment: .leading) {
                Chart()
                VStack(alignment: .leading, spacing: 7) {
                    Text("MEDAL OF HONOR").font(.system(size: 13, weight: .semibold, design: .monospaced))
                        .tracking(3).foregroundStyle(Color(red: 0.88, green: 0.79, blue: 0.57))
                    Text("FRONTLINE").font(.system(size: 49, weight: .black)).tracking(-1.5)
                    Text(Profile.edition.uppercased()).font(.system(size: 13, weight: .medium, design: .monospaced))
                        .tracking(2)
                }
                .foregroundStyle(.white).padding(.leading, 34)
            }
            .frame(height: Profile.classic ? 150 : 120)
            Form {
                Section {
                    if Profile.classic {
                        LabeledContent("Internal resolution", value: "1×   ·   640 × 448")
                    } else {
                        Picker("Campaign aspect", selection: $aspect) {
                            ForEach(CampaignAspect.allCases, id: \.self) { mode in
                                Text(mode.rawValue).tag(mode)
                            }
                        }
                        .pickerStyle(.segmented)
                        .help("Widescreen adds more of the world on either side in single player.")
                        if aspect != .original {
                            Picker("HUD position", selection: $centered) {
                                Text("Screen edges").tag(false)
                                Text("4:3 center").tag(true)
                            }
                            .pickerStyle(.segmented)
                            .help("Place the compass, health and ammo at the edges or keep them within the original frame.")
                        }
                        HStack {
                            Text("Internal resolution")
                            Spacer()
                            Text(picture.dimensions).foregroundStyle(.secondary).monospacedDigit()
                            Picker("Internal resolution", selection: $scale) {
                                ForEach(1...4, id: \.self) { n in Text("\(n)×").tag(n) }
                            }.labelsHidden().pickerStyle(.segmented).frame(width: 190)
                        }
                        Toggle("Accelerate geometry with Metal", isOn: $accelerate)
                            .help("Use the GPU for mesh transforms and original lighting. Turn off to compare the Classic rendering path.")
                        Toggle("Persistent bodies", isOn: $bodies)
                            .disabled(!accelerate)
                            .help(accelerate
                                  ? "Keep fallen enemies visible in loaded areas during the campaign."
                                  : "Turn on Metal geometry to keep fallen enemies visible.")
                        Picker("Anisotropic filtering", selection: $filter) {
                            ForEach(Picture.filters, id: \.self) { n in
                                Text(n == 1 ? "Original" : "\(n)×").tag(n)
                            }
                        }
                        .help("Keep distant textures sharp at shallow angles. Original keeps the GameCube filtering.")
                        Toggle("Smooth edges with 4× MSAA", isOn: $aa)
                    }
                    Toggle("Show FPS and frame time", isOn: $fps)
                        .help("Press F9 while playing to toggle the counter.")
                } header: { Text("Display") } footer: {
                    if picture.aspect == .original {
                        Text("Original 4:3 framing and gameplay. Press F9 to toggle the counter.")
                    } else {
                        Text("A wider campaign view. Menus, movies and split screen stay at 4:3.")
                    }
                }
                Section("Game data") {
                    LabeledContent("GameCube · US revision 0") {
                        if disc != nil {
                            Label("Ready", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
                        } else {
                            Button("Locate extracted disc…") { disc = Disc.choose() }
                        }
                    }
                    LabeledContent("Memory card", value: Profile.edition + " · Slot A")
                }
            }
            .formStyle(.grouped)
            Divider()
            HStack {
                Button { openSettings() } label: { Label("Controls…", systemImage: "gamecontroller") }
                Spacer()
                Button(action: play) { Text("Play").frame(minWidth: 108) }
                    .buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction)
                    .disabled(disc == nil)
            }.controlSize(.large).padding(20)
        }
        .background(Color(nsColor: .windowBackgroundColor))
    }
}

struct LookSection: View {
    @AppStorage("aimGain") private var aim = 1.0
    @AppStorage("scopeGain") private var scope = 1.0

    var body: some View {
        Section("Mouse sensitivity while aiming") {
            slider("Aim", $aim)
            slider("Scope", $scope)
            Button("Reset aim and scope") { aim = 1; scope = 1 }
        }
        .onChange(of: aim) { _, value in EnhancedSetLook(Float(value), Float(scope)) }
        .onChange(of: scope) { _, value in EnhancedSetLook(Float(aim), Float(value)) }
    }

    private func slider(_ name: String, _ value: Binding<Double>) -> some View {
        LabeledContent(name) {
            Slider(value: value, in: 0.25...2, step: 0.05) { Text(name) }.labelsHidden()
            Text(String(format: "%.2f×", value.wrappedValue)).monospacedDigit().frame(width: 58)
        }
    }
}
