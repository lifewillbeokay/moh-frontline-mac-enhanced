import AppKit

@MainActor enum CampaignStates {
    static func prepare() {
        guard !Profile.classic else { return }
        let manager = FileManager.default
        let root = manager.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent(Profile.title, isDirectory: true)
        let build = Bundle.main.object(forInfoDictionaryKey: "FEStateBuild") as? String ?? "Development"
        let folder = root.appendingPathComponent("Campaign States", isDirectory: true)
            .appendingPathComponent(build, isDirectory: true)
        let pic = Profile.saved
        var mode = pic.scale + pic.samples * 8 + pic.aspect.bufferWidth * 128
        if pic.metalMeshes { mode += 1 << 20 }
        if pic.persistentBodies { mode += 1 << 21 }
        mode += pic.anisotropy << 22
        do {
            try manager.createDirectory(
                at: folder, withIntermediateDirectories: true,
                attributes: [.posixPermissions: 0o700])
            if FEStateConfigure(folder.path, Int32(mode)) { return }
        } catch { NSLog("Cannot prepare campaign states: %@", error.localizedDescription) }
        error(
            "Save states will only last for this stage",
            "Close any other copy of Frontline Enhanced and check the Campaign States folder, then reopen the app.")
    }

    static func error(_ heading: String, _ reason: String) {
        let a = NSAlert()
        a.messageText = heading
        a.informativeText = reason
        a.addButton(withTitle: "OK")
        a.runModal()
    }
    static func label(_ i: Int32) -> String {
        let name = i == 0 ? "Quick" : "Slot \(i)"
        let status = FEStateStatus(i)
        if status == -10 {
            let mode = FEStateMode(i)
            let width = (mode >> 7) & 4095
            let aspect = [640: "4:3", 720: "16:10", 800: "16:9", 1040: "21:9"][Int(width)] ?? String(width)
            let meshes = mode & (1 << 20) != 0 ? "Metal" : "GX"
            let bodies = mode & (1 << 21) != 0 ? "Bodies" : "No bodies"
            let aa = ((mode >> 3) & 15) == 4 ? "AA" : "No AA"
            return "\(name) needs \(aspect) \(mode & 7)× \(meshes) \(aa) \(bodies) AF \(mode >> 22)×"
        }
        if status != 0 { return name + "   ·   " + String(cString: FEStateMessage(status)) }
        let n = FEStateLevelID(i)
        let stamp = Date(timeIntervalSince1970: TimeInterval(FEStateDate(i)))
        return name + "   ·   Stage \(n/10)-\(n%10)   ·   " + stamp.formatted(date: .abbreviated, time: .shortened)
    }
    static func load(_ i: Int32) {
        if !FEStatePersistent() {
            if i == 0 { EnhancedQuick(true) }
            return
        }
        let code = FEStateAsk(i)
        if code != 0 {
            let reason: String
            switch code {
            case -9: reason = "Quit this mission to the title screen, then choose Game → Load State again."
            case -10:
                reason =
                    "Restore the original aspect ratio, resolution, antialiasing, texture filtering, mesh and body settings and relaunch."
            case -6: reason = "Wait until the save finishes, then try again."
            case -4: reason = "Open this save with the same build that made it."
            case -2: reason = "Use Quick Save in a mission first."
            default: reason = "No state was loaded. Choose another slot or try again from the title screen."
            }
            error(String(cString: FEStateMessage(code)), reason)
        }
    }
    static func choose() {
        guard FEStatePersistent() else {
            error("Disk saves are unavailable", "Use the pause menu to load a state from this session.")
            return
        }
        let picker = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 368, height: 30))
        picker.autoenablesItems = false
        var first: Int?
        for i in 0..<6 {
            picker.addItem(withTitle: label(Int32(i)))
            let usable = FEStateStatus(Int32(i)) == 0
            picker.item(at: i)?.isEnabled = usable
            if usable && first == nil { first = i }
        }
        picker.selectItem(at: first ?? 0)
        let a = NSAlert()
        a.messageText = "Load a saved state"
        a.informativeText =
            first == nil
            ? "No compatible saves in this build. Press F5 in a mission or use Game → Open Earlier Saves if available."
            : "At the title screen, the saved stage opens automatically. Loading during a mission replaces unsaved progress."
        a.accessoryView = picker
        a.addButton(withTitle: "Load").isEnabled = first != nil
        a.addButton(withTitle: "Cancel").keyEquivalent = "\u{1b}"
        if a.runModal() == .alertFirstButtonReturn && first != nil { load(Int32(picker.indexOfSelectedItem)) }
    }
}
