import AppKit
import SwiftUI

extension Profile {
    @MainActor private(set) static var active: Picture?
    static let scaleKey = "internalScale"
    static let aspectKey = "campaignAspect"
    static let hudKey = "centerHUD"
    static let bodiesKey = "persistentBodies"
    static let meshKey = "metalMeshes"
    static let filterKey = "anisotropy"
    static let aaKey = "multisampling"
    static let spatialKey = "spatialHeadphones"
    static let fpsKey = "showFrameRate"

    static var installedDisc: String? {
        guard let key = Bundle.main.object(forInfoDictionaryKey: "PreparedDisc") as? String,
              let support = FileManager.default.urls(for: .applicationSupportDirectory,
                                                      in: .userDomainMask).first else { return nil }
        return support.appendingPathComponent("Frontline Mac/Discs").appendingPathComponent(key).path
    }

    static let previewKey = "mousePreview"
    static let holdKey = "holdCrouch"

    static func updateLook() {
        let d = UserDefaults.frontline
        func value(_ key: String) -> Float {
            d.object(forKey: key) == nil ? 1 : d.float(forKey: key)
        }
        EnhancedSetLook(value("aimGain"), value("scopeGain"))
    }

    static var saved: Picture {
        let defaults = UserDefaults.frontline
        return Picture(classic: classic, requested: defaults.integer(forKey: scaleKey),
                       antialias: defaults.bool(forKey: aaKey),
                       aspect: CampaignAspect(rawValue: defaults.string(forKey: aspectKey) ?? "") ?? .original,
                       centerHUD: defaults.bool(forKey: hudKey),
                       accelerate: defaults.object(forKey: meshKey) as? Bool ?? true,
                       filter: defaults.integer(forKey: filterKey),
                       bodies: defaults.bool(forKey: bodiesKey))
    }

    @MainActor static func apply() {
        let picture = saved
        active = picture
        EnhancedMission(!classic)
        if !classic {
            let defaults = UserDefaults.frontline
            BotPreferences.shared.apply()
            StickPreferences.apply()
            updateLook()
            _ = EnhancedSpatialAudio(defaults.bool(forKey: spatialKey))
            EnhancedControls(defaults.object(forKey: previewKey) as? Bool ?? true,
                             defaults.bool(forKey: holdKey))
        }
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

@main
struct FrontlineApp: App {
    @NSApplicationDelegateAdaptor private var delegate: AppDelegate
    @ObservedObject private var menu = GameMenu.shared

    var body: some Scene {
        Window(Profile.title, id: "game") {
            ZStack {
                Color.black
                if menu.ready {
                    GameView()
                        .allowsHitTesting(!menu.visible)
                        .accessibilityHidden(menu.visible)
                        .overlay(alignment: .topLeading) { FrameMeter() }
                }
                switch menu.panel {
                case .game: EmptyView()
                case .settings: SettingsPanel(menu: menu)
                case .duel(let lobby): BotSetup(menu: menu, lobby: lobby)
                }
            }
            .frame(minWidth: 640, minHeight: 480)
            .defaultAppStorage(UserDefaults.frontline)
        }
        .defaultSize(width: 880, height: 660)
        .windowResizability(.contentMinSize)
        .commands { FrontlineCommands(menu: menu) }
    }
}

@MainActor
final class GameMenu: ObservableObject {
    static let shared = GameMenu()
    enum Page: String, CaseIterable {
        case keys = "Keyboard & Mouse"
        case pad = "Controller"
        case display = "Display"
        case audio = "Audio"
    }
    enum Panel {
        case game, settings, duel(BotLobby)
    }
    @Published var ready = false
    @Published private(set) var duelAvailable = false
    @Published private(set) var panel = Panel.game {
        didSet { if case .game = panel { pause.reset() } }
    }
    var visible: Bool { if case .game = panel { false } else { true } }
    var settingUpDuel: Bool { if case .duel = panel { true } else { false } }
    private var padReleased = false
    @Published var page = Page.keys
    private var pause = SettingsPause()

    // Consume game-thread requests on the display link's main thread.
    func pollMission() {
        let available = EnhancedMultiplayerAvailable()
        if available != duelAvailable { duelAvailable = available }
        if case .duel(var lobby) = panel {
            let solo = available && EnhancedDuelAvailable()
            if !available {
                panel = .game
            } else if lobby.solo != solo {
                lobby.solo = solo
                panel = .duel(lobby)
            }
        }
        if available && ready && EnhancedTakeMultiplayerSetup() { setupDuel() }
        if EnhancedStickChanged() { StickPreferences.save() }
        if EnhancedTakeSettings() {
            page = .keys
            if ready && !visible { panel = .settings }
        }
    }

    func toggle() {
        guard ready else { return }
        if settingUpDuel { BotLobby.Cue.back.play() }
        panel = visible ? .game : .settings
    }

    func setupDuel() {
        guard ready, duelAvailable, !visible else { return }
        let solo = EnhancedDuelAvailable()
        padReleased = false
        panel = .duel(BotLobby(row: solo ? .map : .local, solo: solo))
        BotLobby.Cue.select.play()
    }

    func duelCommand(_ command: BotLobby.Command, at row: BotLobby.Row? = nil, fromPad: Bool = false) {
        guard case .duel(var lobby) = panel, duelAvailable else { return }
        if let row { lobby.row = row }
        lobby.usingPad = fromPad
        switch lobby.handle(command, BotPreferences.shared) {
        case .stay: panel = .duel(lobby); return
        case .play:
            BotPreferences.shared.apply()
            EnhancedRequestDuel()
        case .local: EnhancedRequestLocal()
        case .close: break
        }
        panel = .game
    }

    func duelPad(_ buttons: UInt16, _ stick: SIMD2<Float>) {
        let held = Int(buttons)
        guard NSApp.isActive, NSApp.keyWindow != nil else { padReleased = false; return }
        let action: BotLobby.Command
        if held & FrontlineButtonB != 0 { action = .back }
        else if held & FrontlineButtonA != 0 { action = .confirm }
        else if held & FrontlineButtonUp != 0 || stick.y > 0.55 { action = .up }
        else if held & FrontlineButtonDown != 0 || stick.y < -0.55 { action = .down }
        else if held & FrontlineButtonLeft != 0 || stick.x < -0.55 { action = .left }
        else if held & FrontlineButtonRight != 0 || stick.x > 0.55 { action = .right }
        else { padReleased = true; return }
        if padReleased { duelCommand(action, fromPad: true) }
        padReleased = false
    }
    func display() {
        guard ready else { return }
        page = .display
        panel = .settings
    }

    // Respect a pre-existing game pause. If a level starts under the panel,
    // pause at the first playable frame. Resume through the game's own menu.
    func pauseIfNeeded(_ playing: Bool) {
        if pause.request(visible: visible, playing: playing) {
            FrontlinePressAction(0, UInt32(FrontlineActionPause))
        }
    }
}

struct FrontlineCommands: Commands {
    @ObservedObject var menu: GameMenu
    @AppStorage(Profile.fpsKey, store: UserDefaults.frontline) private var showFPS = false
    @ObservedObject private var bots = BotPreferences.shared

    // Earlier persistent saves need the exact engine that wrote them.
    // Hand over the process at the desk so only one engine owns the card.
    private static let readers: [Bundle] = {
        guard let folder = Bundle.main.builtInPlugInsURL,
              let files = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
        else { return [] }
        return files.filter { $0.pathExtension == "bundle" }.compactMap { Bundle(url: $0) }
            .filter { $0.executablePath != nil }
    }()

    private func openEarlierSaves() {
        let picker = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 340, height: 30))
        for reader in Self.readers {
            let build = reader.object(forInfoDictionaryKey: "FEStateBuild") as? String
            picker.addItem(withTitle: build.map { "Campaign saves · " + $0.prefix(6) + "…" + $0.suffix(6) } ?? "Original campaign saves")
        }
        let alert = NSAlert()
        if Self.readers.count > 1 { alert.accessoryView = picker }
        alert.messageText = "Restart to open earlier saves?"
        alert.informativeText = "After the restart, choose Game → Load State… at the desk. Quit and reopen Frontline Enhanced to return to the current version."
        alert.addButton(withTitle: "Restart")
        alert.addButton(withTitle: "Cancel")
        guard alert.runModal() == .alertFirstButtonReturn, menu.duelAvailable,
              Self.readers.indices.contains(picker.indexOfSelectedItem),
              let path = Self.readers[picker.indexOfSelectedItem].executablePath else { return }
        if UserDefaults.frontline.synchronize() {
            FEStateDrain()
            unsetenv("FRONTLINE_RESTART")
            _ = execv(path, CommandLine.unsafeArgv)
            FEStateRestartFailed()
        }
        NSAlert(error: CocoaError(.executableLoad)).runModal()
    }

    var body: some Commands {
        CommandGroup(replacing: .appSettings) {
            Button("Settings…") { menu.toggle() }.keyboardShortcut(",", modifiers: .command)
                .disabled(!menu.ready)
        }
        CommandMenu("Game") {
            Button(menu.settingUpDuel ? "Close Bot Setup" : menu.visible ? "Close Settings" : "Settings…") { menu.toggle() }
                .keyboardShortcut(KeyEquivalent("\u{F704}"), modifiers: [])
                .disabled(!menu.ready)
            if !Profile.classic {
                Divider()
                Button("Set Up Bot Match…") { menu.setupDuel() }
                    .keyboardShortcut(KeyEquivalent("\u{F705}"), modifiers: [])
                    .disabled(!menu.duelAvailable || menu.visible)
                Menu("Bot Difficulty") {
                    ForEach(1...bots.count, id: \.self) { port in
                        Picker("Bot \(port)", selection: Binding(
                            get: { bots.skills[port] },
                            set: { bots.setSkill($0, port: port) }
                        )) {
                            ForEach(BotPreferences.levels.indices, id: \.self) { level in
                                Text(BotPreferences.levels[level]).tag(level)
                            }
                        }.pickerStyle(.menu)
                    }
                }
                Toggle("Show Bots in Split Screen", isOn: $bots.split)
                Divider()
                Button("Quick Save") { EnhancedQuick(false) }
                    .keyboardShortcut(KeyEquivalent("\u{F708}"), modifiers: [])
                    .disabled(!menu.ready || menu.visible)
                Button("Load State…") { CampaignStates.choose() }
                    .keyboardShortcut("l", modifiers: [.command, .shift])
                    .disabled(!menu.ready || menu.visible)
                Button("Quick Load") { CampaignStates.load(0) }
                    .keyboardShortcut(KeyEquivalent("\u{F70B}"), modifiers: [])
                    .disabled(!menu.ready || menu.visible)
                if !Self.readers.isEmpty {
                    Button("Open Earlier Saves…") { openEarlierSaves() }
                        .disabled(!menu.duelAvailable || menu.visible)
                }
            }
        }
        CommandGroup(after: .toolbar) {
            Button("Display Settings…") { menu.display() }.disabled(!menu.ready)
            Toggle("Show FPS and frame time", isOn: $showFPS)
                .keyboardShortcut(KeyEquivalent("\u{F70C}"), modifiers: [])
        }
    }
}

private struct SettingsPanel: View {
    @ObservedObject var menu: GameMenu
    @AppStorage(Settings.pauseInBackground) private var pause = true
    @AppStorage(Profile.fpsKey) private var fps = false
    @State private var confirmRestart = false
    @State private var restartFailed = false
    @State private var pending = Profile.saved
    private let gold = Color(red: 0.96, green: 0.79, blue: 0.46)

    var body: some View {
        ZStack {
            Color.black.opacity(0.55)
            VStack(spacing: 0) {
                HStack(spacing: 10) {
                    Image(nsImage: NSApp.applicationIconImage).resizable().frame(width: 42, height: 42)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(Profile.title.uppercased()).font(.caption.bold()).tracking(1.2).foregroundStyle(gold)
                        Text("Settings").font(.title2.bold())
                    }
                    Spacer()
                    Button("Done") { menu.toggle() }
                        .keyboardShortcut(.cancelAction).controlSize(.large)
                }
                .padding(.horizontal, 18).padding(.top, 14)
                Picker("Settings", selection: $menu.page) {
                    ForEach(GameMenu.Page.allCases.filter { !Profile.classic || $0 != .audio }, id: \.self) {
                        Text($0.rawValue).tag($0)
                    }
                }
                .pickerStyle(.segmented).labelsHidden().controlSize(.large)
                .padding(.horizontal, 20).padding(.vertical, 13)
                Divider()
                Group {
                    switch menu.page {
                    case .keys:
                        KeyboardOptions()
                    case .pad:
                        PadBindingsView()
                    case .audio:
                        AudioOptions()
                    case .display:
                        Form {
                            DisplayOptions(pending: $pending)
                            Section("Game") {
                                Toggle("Show FPS and frame time", isOn: $fps)
                                Toggle("Pause in the background", isOn: $pause)
                                LabeledContent("Memory card", value: Profile.edition + " · Slot A")
                            }
                        }
                    }
                }
                .formStyle(.grouped)
                .scrollContentBackground(.hidden)
                .background(.black.opacity(0.17))
                Divider()
                HStack {
                    if Profile.active != pending {
                        Label("Restart to apply picture changes", systemImage: "arrow.clockwise")
                            .foregroundStyle(gold)
                        Spacer()
                        Button("Restart Game…") { confirmRestart = true }.buttonStyle(.borderedProminent)
                    } else {
                        Text("F1 or ⌘,   ·   Settings").foregroundStyle(.secondary)
                        Spacer()
                        Text("F9   ·   FPS").foregroundStyle(.secondary)
                    }
                }
                .font(.callout).frame(height: 44).padding(.horizontal, 20)
            }
            .frame(maxWidth: 590, maxHeight: 590)
            .background(Color(red: 0.115, green: 0.145, blue: 0.135))
            .clipShape(RoundedRectangle(cornerRadius: 18))
            .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(.white.opacity(0.18)))
            .shadow(color: .black.opacity(0.4), radius: 20, y: 8)
            .padding(18)
            .tint(gold)
            .environment(\.colorScheme, .dark)
        }
        .alert("Restart Frontline?", isPresented: $confirmRestart) {
            Button("Cancel", role: .cancel) {}
            Button("Restart Game", role: .destructive) { restart() }
        } message: {
            Text("Unsaved progress will be lost. You can also apply these settings the next time you open Frontline.")
        }
        .alert("Restart failed", isPresented: $restartFailed) {
            Button("OK") {}
        } message: { Text("Quit and reopen Frontline to apply your changes.") }
    }

    private func restart() {
        guard let path = Bundle.main.executablePath, UserDefaults.frontline.synchronize() else {
            restartFailed = true
            return
        }
        // Let an outstanding slot commit before replacing the process.
        FEStateDrain()
        unsetenv("FRONTLINE_RESTART")
        // Preserve command-line disc and memory card overrides across restart.
        _ = execv(path, CommandLine.unsafeArgv)
        FEStateRestartFailed()
        restartFailed = true
    }
}

private struct AudioOptions: View {
    @AppStorage(Profile.spatialKey) private var spatial = false
    @State private var unavailable = false

    var body: some View {
        Form {
            Section("Headphones") {
                Toggle("Spatial audio", isOn: Binding(
                    get: { spatial && !unavailable },
                    set: { enabled in
                        unavailable = !EnhancedSpatialAudio(enabled)
                        spatial = enabled && !unavailable
                    }
                ))
                Text("Hear footsteps, gunfire and impacts around you, above and below. Use stereo headphones and choose Stereo in the game’s audio options.")
                    .foregroundStyle(.secondary)
                if unavailable {
                    Text("Spatial audio is unavailable. The original mix is playing.")
                        .foregroundStyle(.orange)
                }
            }
        }
        .onAppear { unavailable = spatial && !EnhancedSpatialActive() }
    }
}

private struct KeyboardOptions: View {
    @AppStorage(Settings.mouseSensitivity) private var sensitivity = 1.0
    @AppStorage(Settings.invertMouse) private var invert = false
    @AppStorage(Profile.previewKey) private var preview = true
    @AppStorage(Profile.holdKey) private var hold = false

    var body: some View {
        Form {
            Section("Mouse") {
                Slider(value: $sensitivity, in: 0.1...4) {
                    Text("Look speed")
                } minimumValueLabel: { Text("Slow") } maximumValueLabel: { Text("Fast") }
                Toggle("Invert vertical look", isOn: $invert)
                if !Profile.classic {
                    Toggle("Low-latency mouse look", isOn: $preview)
                        .onChange(of: preview) { _, value in EnhancedControls(value, hold) }
                }
            }
            if !Profile.classic {
                LookSection()
                Section("Movement") {
                    Picker("Crouch", selection: $hold) {
                        Text("Toggle").tag(false)
                        Text("Hold").tag(true)
                    }
                    .pickerStyle(.segmented)
                    .onChange(of: hold) { _, value in EnhancedControls(preview, value) }
                }
            }
            ControlsSection()
        }
    }
}

private struct DisplayOptions: View {
    @Binding var pending: Picture
    @AppStorage(Profile.scaleKey) private var scale = 3
    @AppStorage(Profile.aspectKey) private var aspect: CampaignAspect = .original
    @AppStorage(Profile.hudKey) private var centered = false
    @AppStorage(Profile.bodiesKey) private var bodies = false
    @AppStorage(Profile.meshKey) private var accelerate = true
    @AppStorage(Profile.filterKey) private var filter = 1
    @AppStorage(Profile.aaKey) private var aa = false

    private var picture: Picture {
        Picture(classic: Profile.classic, requested: scale, antialias: aa,
                aspect: aspect, centerHUD: centered, accelerate: accelerate, filter: filter, bodies: bodies)
    }

    var body: some View {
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
                Toggle("Persistent bodies", isOn: Binding(
                    get: { picture.persistentBodies },
                    set: { bodies = $0 }
                ))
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
        } header: { Text("Picture") } footer: {
            if !Profile.classic { Text("Picture changes take effect when you restart the game.") }
        }
        .onChange(of: picture, initial: true) { _, value in pending = value }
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

// The in-game controller page and Mac tab share one set of campaign values.
// Store whole percentages so both editors can round-trip them exactly.
enum StickPreferences {
    static let keys = ["padLook", "padAim", "padScope", "padDeadZone", "padInvert", "rumbleStrength"]
    static let defaults = [100, 100, 100, 0, 0, 50]

    static func apply() {
        let store = UserDefaults.frontline
        for (index, key) in keys.enumerated() {
            let value = store.object(forKey: key) as? Int ?? defaults[index]
            EnhancedStickSet(Int32(index), Int32(clamping: value))
        }
    }

    static func save() {
        for (index, key) in keys.enumerated() {
            let value = Int(EnhancedStickGet(Int32(index)))
            UserDefaults.frontline.set(value, forKey: key)
        }
    }
}

struct StickSection: View {
    @State private var values = StickPreferences.defaults

    private func change(_ index: Int, _ value: Int) {
        values[index] = value
        EnhancedStickSet(Int32(index), Int32(value))
        UserDefaults.frontline.set(value, forKey: StickPreferences.keys[index])
    }

    var body: some View {
        Section {
            slider("Look speed", 0)
            slider("Aim speed", 1)
            slider("Scope speed", 2)
            slider("Extra dead zone", 3)
            Toggle("Invert vertical look", isOn: Binding(
                get: { values[4] != 0 }, set: { change(4, $0 ? 1 : 0) }
            ))
            Picker("Rumble strength", selection: Binding(
                get: { values[5] }, set: { change(5, $0) }
            )) {
                Text("Off").tag(0)
                ForEach([25, 50, 75, 100], id: \.self) { Text("\($0)%").tag($0) }
            }
            Button("Reset look and rumble") {
                for (index, value) in StickPreferences.defaults.enumerated() { change(index, value) }
            }
        } header: {
            Text("Campaign controller")
        } footer: {
            Text("Look settings apply on foot. The dead zone adds to the game’s stick filtering. For rumble, leave Vibrate on in the game and use a compatible controller.")
        }
        .onAppear {
            values = StickPreferences.keys.indices.map { Int(EnhancedStickGet(Int32($0))) }
        }
    }

    private func slider(_ name: String, _ index: Int) -> some View {
        LabeledContent(name) {
            Slider(value: Binding(get: { Double(values[index]) }, set: { change(index, Int($0.rounded())) }),
                   in: index == 3 ? 0...40 : 25...300, step: index == 3 ? 1 : 5) {
                Text(name)
            }.labelsHidden()
            Text("\(values[index])%").monospacedDigit().frame(width: 54)
        }
    }
}
