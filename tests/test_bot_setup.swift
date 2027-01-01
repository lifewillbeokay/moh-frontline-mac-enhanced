import SwiftUI

// Stand in for the platform and shell when compiling the real setup panel.
@MainActor
final class GameMenu: ObservableObject {
    var settingUpDuel = true
    func duelCommand(_ command: BotLobby.Command, at row: BotLobby.Row? = nil) {}
}
enum Disc { static func current() -> String? { nil } }
@MainActor func EnhancedDuelSound(_ sound: Int32) { Check.cues.append(sound) }
func EnhancedDecodeMenuImage(_ source: UnsafePointer<UInt8>, _ w: Int32, _ h: Int32,
                             _ pixels: UnsafeMutablePointer<UInt8>) {
    fatalError("Missing data must not reach the texture decoder")
}
@MainActor func EnhancedSetDuelBotCount(_ count: Int32) { Check.count = count }
@MainActor func EnhancedSetDuelArena(_ stage: Int32, _ weapons: Int32) {
    Check.arena = [stage, weapons]
}
@MainActor func EnhancedSetDuelCharacter(_ port: Int32, _ model: Int32) {
    Check.models[Int(port)] = model
}
@MainActor func EnhancedSetBotSkill(_ port: Int32, _ level: Int32) {
    Check.skills[Int(port)] = level
}
@MainActor func EnhancedSetDuelSplit(_ value: Bool) { Check.split = value }
@MainActor func EnhancedSetDuelLimits(_ minutes: Int32, _ kills: Int32) {
    Check.rules = [minutes, kills]
}

@main @MainActor
struct Check {
    static var cues = [Int32]()
    static var models = [Int32](repeating: -1, count: 4)
    static var skills = [Int32](repeating: -1, count: 4)
    static var count: Int32 = -1
    static var split = false
    static var rules = [Int32]()
    static var arena = [Int32]()

    static func main() {
        let suite = UUID().uuidString
        let store = UserDefaults(suiteName: suite)!
        defer { store.removePersistentDomain(forName: suite) }
        let fresh = BotPreferences(store)
        precondition(BotPreferences.levels == ["Easy", "Normal", "Hard", "Expert"])
        precondition(fresh.skills == [0, 1, 0, 2])
        precondition(BotPreferences.startingStars.count == 20)
        for model in 0..<20 {
            fresh.select(model, port: 1)
            precondition(fresh.skills[1] == BotPreferences.startingStars[model] - 1)
            precondition(BotPreferences.levels.indices.contains(fresh.skills[1]))
        }
        store.removePersistentDomain(forName: suite)
        store.set(2, forKey: "botDifficulty")
        store.set(22, forKey: "duelPlayer")
        store.set(500, forKey: "duelKills")
        store.set(9, forKey: "duelBotCount")
        store.set(9, forKey: "duelStage")
        store.set(-1, forKey: "duelWeaponSet")
        store.set(0, forKey: "botDifficulty.9")
        let panel = BotPreferences(store)
        panel.apply()
        precondition(count == 3 && models == [0, 1, 2, 3] && skills == [-1, 2, 2, 2])
        precondition(!split && rules == [5, 5] && arena == [1, 4])
        panel.select(9, port: 1)
        panel.select(9, port: 2)
        precondition(skills == [-1, 0, 0, 2])
        panel.setSkill(1, port: 2)
        panel.setSkill(2, port: 3)
        panel.split = true
        precondition(skills == [-1, 0, 1, 2] && split)
        panel.select(19, port: 0)
        panel.select(-1, port: 1)
        panel.select(20, port: 0)
        panel.select(3, port: 4)
        panel.setSkill(1, port: 0)
        panel.setSkill(4, port: 3)
        let reopened = BotPreferences(store)
        reopened.apply()
        precondition(models == [19, 9, 9, 3] && skills == [-1, 0, 1, 2] && split)
        var lobby = BotLobby()
        func press(_ command: BotLobby.Command) {
            precondition(lobby.handle(command, reopened) == .stay)
        }
        precondition(lobby.row == .map)
        press(.left)
        precondition(reopened.stage == 8)
        for _ in 1...8 { press(.right) }
        press(.down)
        precondition(lobby.row == .weapons)
        for _ in 1...4 { press(.left) }
        precondition(reopened.weapons == 11)
        for _ in 1...11 { press(.right) }
        reopened.selectStage(0)
        reopened.selectWeapons(12)
        BotPreferences(store).apply()
        precondition(arena == [8, 11])
        press(.up)
        press(.up)
        precondition(lobby.row == .local && cues.last == 0)
        let before = cues
        precondition(lobby.handle(.confirm, reopened) == .local && cues == before)
        press(.up)
        precondition(lobby.row == .start)
        lobby.solo = false
        precondition(lobby.row == .local)
        press(.up)
        precondition(lobby.row == .characters)
        press(.down)
        lobby.solo = true
        press(.up)
        press(.up)
        press(.confirm)
        precondition(lobby.row == .portrait(1) && cues.last == 1)
        press(.up)
        press(.right)
        precondition(reopened.models == [0, 9, 9, 3])
        press(.confirm)
        press(.left)
        precondition(reopened.models[1] == 8 && skills[1] == 2)
        press(.right)
        precondition(skills[1] == 0)
        for port in 1...3 {
            precondition(lobby.row == .portrait(port))
            press(.confirm)
            precondition(lobby.row == .difficulty(port))
            press(.right)
            if port == 3 {
                precondition(skills[3] == 3 && BotPreferences(store).skills[3] == 3)
                press(.right)
                precondition(skills[3] == 0)
                press(.left)
                precondition(skills[3] == 3)
            }
            press(.confirm)
        }
        precondition(skills == [-1, 1, 2, 3] && lobby.row == .done)
        press(.confirm)
        precondition(!lobby.selecting && lobby.handle(.confirm, reopened) == .play)
        press(.down)
        press(.down)
        press(.down)
        press(.down)
        press(.right)
        precondition(lobby.row == .count && reopened.count == 1)
        press(.down)
        press(.right)
        press(.down)
        press(.left)
        press(.down)
        press(.confirm)
        BotPreferences(store).apply()
        precondition(!split && rules == [10, 3] && count == 1)
        press(.down)
        press(.confirm)
        press(.down)
        press(.down)
        precondition(lobby.row == .done)
        press(.back)
        precondition(lobby.row == .characters && lobby.handle(.back, reopened) == .close)
        precondition(cues.suffix(2) == [2, 2])
        reopened.setCount(3)
        BotPreferences(store).apply()
        precondition(models == [0, 9, 9, 3] && skills == [-1, 1, 2, 3] && count == 3)
        press(.hover(.portrait(2)))
        precondition(lobby.row == .portrait(2) && cues.last == 0)
        press(.rate(port: 2, level: 3))
        precondition(lobby.row == .difficulty(2) && skills[2] == 3 && cues.last == 1)
        precondition(BotLobby.Command.keys[36] == .confirm && BotLobby.Command.keys[53] == .back)
        precondition(BotLobby.Command.keys[123] == .left && BotLobby.Command.keys[0] == nil)
        let roster = BotRoster.current
        precondition(roster.maps.count == 8 && roster.mapNames.count == 8 && roster.weapons.count == 11)
        precondition(roster.weapons.count == BotPreferences.starters.count)
        precondition(roster.weapons.count == BotPreferences.setNames.count)
        precondition(roster.names.count == 20 && roster.portraits.allSatisfy { $0 == nil })
        var truncated = Data(repeating: 0, count: 576)
        truncated[0...3] = Data("SHPG".utf8)
        truncated[23] = 48
        truncated[48] = 0x1e
        truncated[53] = 104
        truncated[55] = 224
        precondition(BotRoster.image(truncated) == nil)
    }
}
