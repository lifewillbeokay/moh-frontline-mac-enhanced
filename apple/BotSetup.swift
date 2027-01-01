import AppKit
import SwiftUI

@MainActor
final class BotPreferences: ObservableObject {
    static let shared = BotPreferences()
    private let defaults: UserDefaults
    private static let modelKeys = ["duelPlayer", "duelBot", "duelBot.2", "duelBot.3"]
    static let levels = ["Easy", "Normal", "Hard", "Expert"]
    // Frontline roster order, in stars. These are starting suggestions,
    // so existing per-slot, per-model and legacy global choices win.
    static let startingStars = [
        4, 2, 1, 3, 3, 4, 2, 1, 2, 4,
        1, 3, 4, 3, 1, 2, 3, 2, 1, 4
    ]
    static let stages = Array(1...8)
    static let weaponSets = Array(1...11)
    static let setNames = ["Explosives", "Covert", "Heavy Weapons", "Automatics",
                           "US Balanced", "German Balanced", "Allied", "Axis",
                           "Rockets", "Grenades", "Shotguns"]
    static let starters = ["Bazooka", "Silenced Pistol", "STG-44", "Thompson", "Colt .45",
                           "Walther P38", "M1 Garand", "Gewehr 43", "Bazooka", "Mark II", "Shotgun"]
    @Published private(set) var models: [Int]
    @Published private(set) var skills: [Int]
    @Published private(set) var count: Int
    @Published private(set) var stage: Int
    @Published private(set) var weapons: Int
    static let limits = [3, 5, 10, 15, 20]
    @Published var minutes: Int { didSet { defaults.set(minutes, forKey: "duelMinutes") } }
    @Published var kills: Int { didSet { defaults.set(kills, forKey: "duelKills") } }
    @Published var split: Bool {
        didSet {
            defaults.set(split, forKey: "botSplitScreen")
            EnhancedSetDuelSplit(split)
        }
    }

    private static func difficulty(_ port: Int, _ model: Int, _ defaults: UserDefaults) -> Int {
        // Start from this character's last rating. Remember overrides
        // separately so two copies of a character can play differently.
        let initial = startingStars[model] - 1
        let value = defaults.object(forKey: "botSkill.\(port).\(model)") as? Int
            ?? defaults.object(forKey: "botDifficulty.\(model)") as? Int
            ?? defaults.object(forKey: "botDifficulty") as? Int ?? initial
        return levels.indices.contains(value) ? value : initial
    }

    init(_ defaults: UserDefaults = .standard) {
        self.defaults = defaults
        func model(_ key: String, _ fallback: Int) -> Int {
            let i = defaults.object(forKey: key) as? Int ?? fallback
            return (0..<20).contains(i) ? i : fallback
        }
        let lineup = Self.modelKeys.enumerated().map { model($0.element, $0.offset) }
        let bots = defaults.integer(forKey: "duelBotCount")
        let map = defaults.integer(forKey: "duelStage")
        let set = defaults.integer(forKey: "duelWeaponSet")
        stage = Self.stages.contains(map) ? map : 1
        weapons = Self.weaponSets.contains(set) ? set : 4
        let time = defaults.integer(forKey: "duelMinutes")
        let score = defaults.integer(forKey: "duelKills")
        minutes = Self.limits.contains(time) ? time : 5
        kills = Self.limits.contains(score) ? score : 5
        count = (1...3).contains(bots) ? bots : 3
        models = lineup
        skills = [0] + (1...3).map { Self.difficulty($0, lineup[$0], defaults) }
        split = defaults.bool(forKey: "botSplitScreen")
    }

    func setCount(_ bots: Int) {
        guard (1...3).contains(bots) else { return }
        count = bots
        defaults.set(bots, forKey: "duelBotCount")
    }

    func selectStage(_ value: Int) {
        guard Self.stages.contains(value) else { return }
        stage = value
        defaults.set(value, forKey: "duelStage")
    }

    func selectWeapons(_ value: Int) {
        guard Self.weaponSets.contains(value) else { return }
        weapons = value
        defaults.set(value, forKey: "duelWeaponSet")
    }

    func select(_ model: Int, port: Int) {
        guard models.indices.contains(port), (0..<20).contains(model) else { return }
        models[port] = model
        defaults.set(model, forKey: Self.modelKeys[port])
        if port > 0 {
            skills[port] = Self.difficulty(port, model, defaults)
            EnhancedSetBotSkill(Int32(port), Int32(skills[port]))
        }
    }

    func setSkill(_ level: Int, port: Int) {
        guard (1...3).contains(port), Self.levels.indices.contains(level) else { return }
        skills[port] = level
        let model = models[port]
        for slot in 1...3 where models[slot] == model {
            defaults.set(skills[slot], forKey: "botSkill.\(slot).\(model)")
        }
        defaults.set(level, forKey: "botDifficulty.\(model)")
        EnhancedSetBotSkill(Int32(port), Int32(level))
    }

    func apply() {
        EnhancedSetDuelArena(Int32(stage), Int32(weapons))
        EnhancedSetDuelBotCount(Int32(count))
        for port in 0...count {
            EnhancedSetDuelCharacter(Int32(port), Int32(models[port]))
            if port > 0 { EnhancedSetBotSkill(Int32(port), Int32(skills[port])) }
        }
        EnhancedSetDuelLimits(Int32(minutes), Int32(kills))
        EnhancedSetDuelSplit(split)
    }
}

// The shell contains full-size character photos as well as the level and
// weapon sheets. Read them in place from the player's prepared disc.
@MainActor
struct BotRoster {
    static let current = BotRoster(disc: Disc.current())
    let names: [String]
    let portraits: [NSImage?]
    let mapNames: [String]
    let maps, weapons: [NSImage?]
    let desk, paper: NSImage?

    // A GameCube CMPR block contains 8x8 pixels, including edge padding.
    static func image(_ data: Data?) -> NSImage? {
        guard let shape = data, shape.count >= 64, shape.starts(with: "SHPG".utf8),
              shape[20...23].elementsEqual([0, 0, 0, 48]), shape[48] == 0x1e else { return nil }
        let w = Int(shape[52]) * 256 + Int(shape[53])
        let h = Int(shape[54]) * 256 + Int(shape[55])
        guard (1...640).contains(w), (1...448).contains(h),
              shape.count >= 64 + ((w + 7) / 8) * ((h + 7) / 8) * 32,
              let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: w, pixelsHigh: h,
                  bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                  colorSpaceName: .deviceRGB, bitmapFormat: .alphaNonpremultiplied,
                  bytesPerRow: w * 4, bitsPerPixel: 32), let pixels = bitmap.bitmapData else { return nil }
        shape.withUnsafeBytes { (bytes: UnsafeRawBufferPointer) in
            EnhancedDecodeMenuImage(bytes.baseAddress!.advanced(by: 64).assumingMemoryBound(to: UInt8.self),
                                    Int32(w), Int32(h), pixels)
        }
        let image = NSImage(size: NSSize(width: w, height: h))
        image.addRepresentation(bitmap)
        return image
    }

    init(disc: String?) {
        func archive(_ file: String, matching: (String) -> Bool) -> [String: Data] {
            guard let disc, let data = try? Data(contentsOf: URL(fileURLWithPath: disc)
                    .appendingPathComponent("files/DATA/" + file), options: .mappedIfSafe),
                  data.count >= 6, data.starts(with: [0xc0, 0xfb]) else { return [:] }
            func number(_ i: Int, _ length: Int) -> Int {
                data[i..<(i + length)].reduce(0) { $0 * 256 + Int($1) }
            }
            var files = [String: Data]()
            var i = 6
            for _ in 0..<number(4, 2) {
                guard i + 6 < data.count, let end = data[(i + 6)...].firstIndex(of: 0) else { break }
                let start = number(i, 3), size = number(i + 3, 3)
                let name = String(decoding: data[(i + 6)..<end], as: UTF8.self)
                if matching(name), start + size <= data.count {
                    files[name] = data.subdata(in: start..<(start + size))
                }
                i = end + 1
            }
            return files
        }

        let mapFiles = BotPreferences.stages.map { String(format: "levelset_%02d.gsh", $0) }
        let weaponFiles = BotPreferences.weaponSets.map { String(format: "weaponset_%02d.gsh", $0) }
        let assets = Set(["Multiplayer_Main.SCR", "MP_WeapLvlSets.SCR",
                          "Main_Master.gsh", "Difficulty_master.gsh"] + mapFiles + weaponFiles)
        let shell = archive("SHELL/shell.viv") {
            assets.contains($0) || ($0.hasPrefix("Model") && $0.hasSuffix(".gsh"))
        }
        var labels = [String]()
        if let script = shell["Multiplayer_Main.SCR"], let first = script.range(of: Data("Jimmy Patterson\0".utf8)) {
            let separator = Data([0x25, 0x73, 0, 0xff])
            var i = first.lowerBound
            while labels.count < 20, let end = script[i...].firstIndex(of: 0), end - i <= 32 {
                labels.append(String(decoding: script[i..<end], as: UTF8.self))
                guard let next = script.range(of: separator, in: end..<script.count) else { break }
                i = next.upperBound
            }
        }
        names = labels.count == 20 ? labels : (1...20).map { "Character \($0)" }
        portraits = (1...20).map { Self.image(shell[String(format: "Model%02d.gsh", $0)]) }
        var titles = [String]()
        if let script = shell["MP_WeapLvlSets.SCR"],
           let first = script.range(of: Data("Bull's-eye Bridge\0".utf8)) {
            var i = first.lowerBound
            while titles.count < mapFiles.count, let end = script[i...].firstIndex(of: 0),
                  end > i, end - i <= 40 {
                titles.append(String(decoding: script[i..<end], as: UTF8.self))
                i = end + 1
                while i < script.count && script[i] == 0xff { i += 1 }
            }
        }
        mapNames = titles.count == mapFiles.count ? titles : BotPreferences.stages.map { "Map \($0)" }
        maps = mapFiles.map { Self.image(shell[$0]) }
        weapons = weaponFiles.map { Self.image(shell[$0]) }
        desk = Self.image(shell["Main_Master.gsh"])
        paper = Self.image(shell["Difficulty_master.gsh"])
    }
}

// The same choices and transitions serve mouse, keyboard and controller.
struct BotLobby {
    // Frontline shell events from the Options and Multiplayer scripts.
    enum Cue: Int32 {
        case change = 0, select = 1, back = 2
        @MainActor func play() { EnhancedDuelSound(rawValue) }
    }
    enum Row: Equatable {
        case map, weapons, count, time, kills, split, characters, start, local
        case portrait(Int), difficulty(Int), done
    }
    enum Command { case up, down, left, right, confirm, back }
    enum Result { case stay, play, local, close }
    static let rules: [Row] = [.map, .weapons, .count, .time, .kills, .split, .characters, .start, .local]
    var row = Row.map
    var usingPad = false
    var solo = true {
        didSet { if !solo && row == .start { row = .local } }
    }
    var selecting: Bool { !Self.rules.contains(row) }

    @MainActor mutating func handle(_ command: Command, _ choices: BotPreferences) -> Result {
        let direction = command == .up || command == .left ? -1 : 1
        func step<T: Equatable>(_ list: [T], _ current: T) -> T {
            let i = list.firstIndex(of: current) ?? 0
            return list[(i + list.count + direction) % list.count]
        }
        let slots: [Row] = [.portrait(0)] + (1...choices.count).flatMap {
            [Row.portrait($0), .difficulty($0)]
        } + [.done]
        switch command {
        case .back:
            Cue.back.play()
            if !selecting { return .close }
            row = .characters
        case .up, .down:
            let rules = solo ? Self.rules : Self.rules.filter { $0 != .start }
            row = step(selecting ? slots : rules, row)
            Cue.change.play()
        case .confirm where row == .local:
            return .local // The original lobby plays its own selection sound.
        case .confirm where row == .start && solo:
            Cue.select.play()
            return .play
        case .confirm where row == .characters:
            row = .portrait(1)
            Cue.select.play()
        case .confirm where selecting:
            row = row == .done ? (solo ? .start : .local) : step(slots, row)
            Cue.select.play()
        case .left, .right, .confirm:
            switch row {
            case .map: choices.selectStage(step(BotPreferences.stages, choices.stage))
            case .weapons: choices.selectWeapons(step(BotPreferences.weaponSets, choices.weapons))
            case .count: choices.setCount(step([1, 2, 3], choices.count))
            case .time: choices.minutes = step(BotPreferences.limits, choices.minutes)
            case .kills: choices.kills = step(BotPreferences.limits, choices.kills)
            case .split: choices.split.toggle()
            case .portrait(let port):
                choices.select((choices.models[port] + direction + 20) % 20, port: port)
            case .difficulty(let port):
                choices.setSkill(step(Array(BotPreferences.levels.indices), choices.skills[port]), port: port)
            default: return .stay
            }
            Cue.change.play()
        }
        return .stay
    }
}

struct BotSetup: View {
    @ObservedObject var menu: GameMenu
    @ObservedObject private var choices = BotPreferences.shared
    @State private var keyboard: Any?
    private let art = BotRoster.current
    private let highlight = Color(red: 1, green: 0.90, blue: 0.28)
    private let ivory = Color(red: 1, green: 0.98, blue: 0.91)
    private let brass = Color(red: 0.91, green: 0.72, blue: 0.39)

    private func label(_ text: String, size: CGFloat = 17, color: Color? = nil) -> some View {
        Text(verbatim: text).font(.custom("Georgia-Bold", fixedSize: size))
            .lineLimit(1).minimumScaleFactor(0.8).foregroundStyle(color ?? ivory)
            .shadow(color: .black, radius: 1, y: 1.5).shadow(color: .black, radius: 1)
    }

    private func sheet(_ image: NSImage?) -> some View {
        Group {
            if let image {
                Image(nsImage: image).resizable().interpolation(.high)
            } else {
                Color(red: 0.22, green: 0.21, blue: 0.15)
            }
        }
    }

    private var header: some View {
        let steel = Color(red: 0.23, green: 0.28, blue: 0.32)
        return ZStack {
            Rectangle().fill(LinearGradient(colors: [.gray, steel, .black, steel, .gray],
                                            startPoint: .top, endPoint: .bottom))
            sheet(art.paper).frame(width: 696, height: 487).frame(width: 552, height: 48).clipped()
                .contrast(1.6)
                .overlay(LinearGradient(colors: [brass.opacity(0.60), Color.brown.opacity(0.32),
                                                 brass.opacity(0.46)],
                                        startPoint: .top, endPoint: .bottom))
                .overlay(LinearGradient(colors: [.black.opacity(0.45), .clear, .white.opacity(0.18),
                                                 .clear, .black.opacity(0.55)],
                                        startPoint: .leading, endPoint: .trailing))
                .overlay(Rectangle().strokeBorder(.black.opacity(0.8), lineWidth: 2))
            HStack {
                ForEach(0..<2) { i in
                    if i == 1 { Spacer() }
                    Circle().fill(LinearGradient(colors: [.white, steel, .black],
                                                  startPoint: .topLeading, endPoint: .bottomTrailing))
                        .frame(width: 8, height: 8).shadow(color: .black, radius: 1, y: 1)
                }
            }.padding(.horizontal, 20)
            Text(menu.lobby.selecting ? "CHARACTER SELECT" : "MULTIPLAYER SETUP")
                .font(.custom("Georgia-Bold", fixedSize: 31)).tracking(0.4)
                .foregroundStyle(Color(red: 0.12, green: 0.16, blue: 0.20))
                .shadow(color: .white.opacity(0.7), radius: 0, y: 1)
                .shadow(color: .black, radius: 0, y: -0.7)
        }.frame(width: 566, height: 60)
            .overlay(Rectangle().strokeBorder(.black.opacity(0.65), lineWidth: 1))
            .shadow(color: .black.opacity(0.8), radius: 4, y: 3)
    }

    private var chart: some View {
        Canvas { context, size in
            let bounds = CGRect(origin: .zero, size: size)
            var grid = Path()
            for x in stride(from: 0, to: Int(size.width), by: 46) {
                grid.addRect(CGRect(x: x, y: 0, width: 1, height: Int(size.height)))
            }
            for y in stride(from: 0, to: Int(size.height), by: 46) {
                grid.addRect(CGRect(x: 0, y: y, width: Int(size.width), height: 1))
            }
            context.fill(grid, with: .color(brass.opacity(0.08)))
            context.stroke(Path(bounds), with: .color(brass.opacity(0.4)), lineWidth: 1)
            var ticks = Path()
            for x in stride(from: 0, through: Int(size.width), by: 23) {
                ticks.addRect(CGRect(x: x, y: Int(size.height) - 7, width: 1, height: 7))
            }
            context.fill(ticks, with: .color(brass.opacity(0.32)))
        }
        .frame(width: 552, height: 368)
        .background(Color(red: 0.065, green: 0.071, blue: 0.045).opacity(0.79))
    }

    private func hover(_ row: BotLobby.Row, _ inside: Bool) {
        if inside && menu.lobby.row != row {
            menu.lobby.usingPad = false
            menu.lobby.row = row
            BotLobby.Cue.change.play()
        }
    }

    private func action(_ text: String, _ row: BotLobby.Row, size: CGFloat = 19) -> some View {
        Button {
            menu.lobby.row = row
            menu.duelCommand(.confirm)
        } label: {
            HStack(spacing: 6) {
                Image(systemName: "arrowtriangle.right.fill").font(.system(size: 11))
                    .foregroundStyle(highlight).opacity(menu.lobby.row == row ? 1 : 0)
                label(text, size: size, color: menu.lobby.row == row ? highlight : ivory)
                Color.clear.frame(width: 11, height: 1)
            }.frame(height: 32).contentShape(Rectangle())
        }.onHover { hover(row, $0) }
    }

    private func arrow(_ row: BotLobby.Row, _ right: Bool, _ title: String, width: CGFloat = 30) -> some View {
        Button {
            menu.lobby.row = row
            menu.duelCommand(right ? .right : .left)
        } label: {
            Image(systemName: right ? "arrowtriangle.right.fill" : "arrowtriangle.left.fill")
                .font(.system(size: 13))
                .foregroundStyle(menu.lobby.row == row ? highlight : ivory.opacity(0.65))
                .shadow(color: .black, radius: 1, y: 1)
                .frame(width: width, height: 30).contentShape(Rectangle())
        }.accessibilityLabel((right ? "Next " : "Previous ") + title)
    }

    private func rule(_ title: String, _ text: String, _ row: BotLobby.Row? = nil) -> some View {
        let wide = row == .map || row == .weapons
        return HStack(spacing: 0) {
            label(title, color: row == menu.lobby.row ? highlight : ivory)
                .frame(width: 133, alignment: .leading)
            if let row {
                arrow(row, false, title)
                Button {
                    menu.lobby.row = row
                    menu.duelCommand(.right)
                } label: {
                    label(text, size: 16, color: menu.lobby.row == row ? highlight : ivory)
                        .frame(width: wide ? 337 : 110, height: 30, alignment: wide ? .leading : .center)
                        .contentShape(Rectangle())
                }
                arrow(row, true, title)
            } else {
                label(text, size: 16).padding(.leading, 12)
            }
        }.frame(height: 31)
            .onHover { if let row { hover(row, $0) } }
    }

    private var setup: some View {
        ZStack(alignment: .topLeading) {
            if let map = art.maps[choices.stage - 1] {
                sheet(map).frame(width: 219, height: 179)
                    .overlay(Rectangle().strokeBorder(ivory.opacity(0.8), lineWidth: 2))
                    .rotationEffect(.degrees(-3)).shadow(color: .black, radius: 5, y: 4)
                    .position(x: 480, y: 247)
            }
            if let weapons = art.weapons[choices.weapons - 1] {
                sheet(weapons).frame(width: 245, height: 51)
                    .overlay(Rectangle().strokeBorder(ivory.opacity(0.7), lineWidth: 1))
                    .rotationEffect(.degrees(4)).shadow(color: .black, radius: 4, y: 3)
                    .position(x: 451, y: 342)
            }
            label("Starts with " + BotPreferences.starters[choices.weapons - 1], size: 14, color: brass)
                .position(x: 451, y: 394)
            VStack(alignment: .leading, spacing: 0) {
                rule("Map", "\(art.mapNames[choices.stage - 1])  (7_\(choices.stage))", .map)
                rule("Weapon Set", "\(choices.weapons)  ·  \(BotPreferences.setNames[choices.weapons - 1])", .weapons)
                rule("Game Type", "Free For All")
                rule("Bots", "\(choices.count)", .count)
                rule("Time Limit", "\(choices.minutes) minutes", .time)
                rule("Kill Limit", "\(choices.kills) kills", .kills)
                rule("Split Screen", choices.split ? "On" : "Off", .split)
                action("Character Select", .characters).padding(.leading, -17).padding(.top, 6)
                if menu.lobby.solo {
                    action("Start Bot Match", .start, size: 22).padding(.leading, -17).padding(.top, 6)
                } else {
                    label("Disconnect extra controllers for bots", size: 14, color: brass)
                        .frame(height: 38)
                }
                Rectangle().fill(brass.opacity(0.5)).frame(width: 248, height: 1).padding(.vertical, 6)
                action("Local Multiplayer", .local).padding(.leading, -17)
            }.offset(x: 62, y: 83)
        }.frame(width: 640, height: 480)
    }

    // Match the four native radar and scoreboard colors.
    private let stripes = [
        Color(red: 0.52, green: 0.12, blue: 0.10), Color(red: 0.52, green: 0.36, blue: 0.06),
        Color(red: 0.10, green: 0.36, blue: 0.13), Color(red: 0.12, green: 0.25, blue: 0.55)
    ]

    private func character(_ port: Int) -> some View {
        let row = BotLobby.Row.portrait(port)
        let model = choices.models[port]
        let title = port == 0 ? "Player 1" : "Bot \(port)"
        let active = menu.lobby.row == row
        let stripe = stripes[port]
        return VStack(spacing: 5) {
            label(title, size: 19, color: active ? highlight : ivory).frame(height: 23)
            HStack(spacing: 0) {
                arrow(row, false, title, width: 24)
                Button {
                    menu.lobby.row = row
                    menu.duelCommand(.right)
                } label: {
                    sheet(art.portraits[model]).frame(width: 86, height: 185)
                        .padding(2).background(active ? highlight : ivory.opacity(0.7))
                        .shadow(color: .black, radius: 4, y: 3)
                }.accessibilityLabel(title + ", " + art.names[model])
                arrow(row, true, title, width: 24)
            }
            Text(verbatim: art.names[model]).font(.custom("Georgia-Bold", fixedSize: 14))
                .lineLimit(2).minimumScaleFactor(0.82).multilineTextAlignment(.center)
                .foregroundStyle(ivory).shadow(color: .black, radius: 1, y: 1)
                .frame(width: 126, height: 37)
                .background(LinearGradient(colors: [.clear, stripe, stripe, .clear],
                                           startPoint: .leading, endPoint: .trailing))
        }.onHover { hover(row, $0) }
    }

    private func difficulty(_ port: Int) -> some View {
        let row = BotLobby.Row.difficulty(port)
        let skill = choices.skills[port]
        let title = "Bot \(port) difficulty"
        return VStack(spacing: 0) {
            HStack(spacing: 0) {
                arrow(row, false, title, width: 24)
                ForEach(BotPreferences.levels.indices, id: \.self) { level in
                    Button {
                        menu.lobby.row = row
                        choices.setSkill(level, port: port)
                        BotLobby.Cue.select.play()
                    } label: {
                        Image(systemName: level <= skill ? "star.fill" : "star")
                            .font(.system(size: 16))
                            .foregroundStyle(level <= skill ? highlight : ivory.opacity(0.7))
                            .shadow(color: .black, radius: 1, y: 1)
                            .frame(width: 21, height: 28).contentShape(Rectangle())
                    }.accessibilityLabel(title + ", " + BotPreferences.levels[level])
                }
                arrow(row, true, title, width: 24)
            }
            label(BotPreferences.levels[skill], size: 15, color: menu.lobby.row == row ? highlight : ivory)
        }.onHover { hover(row, $0) }
    }

    private var characters: some View {
        ZStack {
            HStack(alignment: .top, spacing: 0) {
                ForEach(0...choices.count, id: \.self) { port in
                    VStack(spacing: 4) {
                        character(port)
                        if port > 0 { difficulty(port) }
                        else { label("Difficulty", size: 14, color: brass).frame(height: 30) }
                    }.frame(maxWidth: .infinity)
                }
            }.frame(width: 552).position(x: 320, y: 235)
            action("DONE", .done, size: 19).position(x: 320, y: 413)
        }
    }

    private func prompt(_ key: String, _ text: String, _ color: Color) -> some View {
        HStack(spacing: 6) {
            Text(verbatim: key).font(.system(size: 12, weight: .bold))
                .padding(.horizontal, 6).frame(minWidth: 22, minHeight: 22)
                .background(color.gradient, in: Capsule())
                .overlay(Capsule().strokeBorder(ivory.opacity(0.5)))
            label(text, size: 14)
        }.shadow(color: .black, radius: 1, y: 2)
    }

    private var footer: some View {
        let pad = menu.lobby.usingPad
        return HStack {
            prompt(pad ? "✚" : "← ↑ ↓ →", "CHANGE", Color(white: 0.22))
            Spacer()
            Button { menu.duelCommand(.confirm) } label: {
                prompt(pad ? "A" : "Return", "CONFIRM", Color(red: 0.10, green: 0.39, blue: 0.12))
            }
            Spacer()
            Button { menu.duelCommand(.back) } label: {
                prompt(pad ? "B" : "Esc", "BACK", Color(red: 0.6, green: 0.12, blue: 0.08))
            }
        }.frame(width: 548)
    }

    private func listen() {
        // The game surface normally owns keyboard focus. Consume just the
        // lobby keys for this overlay, leaving system shortcuts available.
        keyboard = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            let handled: Bool = MainActor.assumeIsolated {
                guard menu.settingUpDuel, event.window?.isKeyWindow == true,
                      event.modifierFlags.intersection([.command, .control, .option]).isEmpty else { return false }
                let command: BotLobby.Command
                switch event.keyCode {
                case 123: command = .left
                case 124: command = .right
                case 125: command = .down
                case 126: command = .up
                case 36, 76: command = .confirm
                case 53: command = .back
                default: return false
                }
                if !event.isARepeat || (command != .confirm && command != .back) {
                    menu.duelCommand(command)
                }
                return true
            }
            return handled ? nil : event
        }
    }

    var body: some View {
        GeometryReader { bounds in
            let scale = min(bounds.size.width / 640, bounds.size.height / 480)
            ZStack {
                sheet(art.desk).frame(width: 816, height: 571).offset(y: -15)
                    .frame(width: 640, height: 480).clipped()
                Color.black.opacity(0.18)
                chart.position(x: 320, y: 251)
                header.position(x: 320, y: 40)
                if menu.lobby.selecting { characters } else { setup }
                footer.position(x: 320, y: 457)
            }.frame(width: 640, height: 480).clipped()
                .buttonStyle(.plain).foregroundStyle(.white)
                .scaleEffect(scale)
                .position(x: bounds.size.width / 2, y: bounds.size.height / 2)
        }.background(.black)
            .onAppear { listen() }
            .onDisappear {
                if let keyboard { NSEvent.removeMonitor(keyboard) }
                keyboard = nil
            }
    }
}
