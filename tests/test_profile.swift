import Foundation

@main
enum ProfileCheck {
    static func main() throws {
        let classic = CommandLine.arguments.contains("--classic")
        precondition(Profile.title == (classic ? "Frontline Classic" : "Frontline Enhanced"))
        precondition((UserDefaults.frontline === UserDefaults.standard) == !classic)
        if let i = CommandLine.arguments.firstIndex(of: "-memoryCard") {
            precondition(UserDefaults.frontline.string(forKey: "memoryCard") == CommandLine.arguments[i + 1])
            let card = URL(fileURLWithPath: CommandLine.arguments[i + 1]).appendingPathComponent(Profile.title)
            try Profile.prepareCard(nil)
            try Profile.prepareCard("")
            try Profile.prepareCard(card.path)
            let file = card.appendingPathComponent("existing.gci")
            try Data([1, 2, 3]).write(to: file)
            try Profile.prepareCard(card.path)
            let contents = try Data(contentsOf: file)
            precondition(contents == Data([1, 2, 3]))
            do {
                try Profile.prepareCard(file.path)
                preconditionFailure("A file cannot be used as a card directory")
            } catch {}
        }

        var pause = SettingsPause()
        precondition(!pause.request(visible: false, playing: true))
        precondition(!pause.request(visible: true, playing: false))
        precondition(pause.request(visible: true, playing: true))
        precondition(!pause.request(visible: true, playing: true))
        pause.reset()
        precondition(!pause.request(visible: true, playing: false))
        precondition(pause.request(visible: true, playing: true))
        for requested in 0...5 {
            let classic = Picture(classic: true, requested: requested, antialias: true)
            precondition(!classic.metalMeshes)
            precondition(classic.dimensions == "640 × 448" && classic.lines == 480 && classic.samples == 1)
            let enhanced = Picture(classic: false, requested: requested, antialias: true)
            let valid = (1...4).contains(requested) ? requested : 3
            precondition(enhanced.lines == valid * 480 && enhanced.samples == 4)
            precondition(enhanced.dimensions == "\(valid * 640) × \(valid * 448)")
        }
        let defaults = Picture(classic: false, requested: 0, antialias: false)
        precondition(defaults.metalMeshes && !defaults.persistentBodies)
        for classic in [false, true] {
            for metal in [false, true] {
                let picture = Picture(classic: classic, requested: 3, antialias: false,
                                      accelerate: metal, filter: 16, bodies: true)
                precondition(picture.anisotropy == (classic ? 1 : 16))
                precondition(picture.persistentBodies == (!classic && metal))
            }
        }
        precondition(defaults.anisotropy == 1)
        for value in [-2, 0, 1, 2, 3, 4, 8, 16, 32] {
            for metal in [false, true] {
                let enhanced = Picture(classic: false, requested: 3, antialias: true,
                                       accelerate: metal, filter: value)
                let classic = Picture(classic: true, requested: 3, antialias: true,
                                      accelerate: metal, filter: value)
                precondition(enhanced.anisotropy == ([2, 4, 8, 16].contains(value) ? value : 1))
                precondition(enhanced.metalMeshes == metal && enhanced.samples == 4)
                precondition(classic.anisotropy == 1 && !classic.metalMeshes)
            }
        }
        precondition(!Picture(classic: false, requested: 3, antialias: false,
                              accelerate: false).metalMeshes)
        precondition(defaults.scale == 3 && defaults.samples == 1)
        precondition(defaults.aspect == .original && !defaults.centeredHUD)
        let widths = [640, 720, 800, 1040]
        precondition(CampaignAspect.allCases.map(\.bufferWidth) == widths)
        for (index, aspect) in CampaignAspect.allCases.enumerated() {
            let reference = Picture(classic: true, requested: 4, antialias: true,
                                    aspect: aspect, centerHUD: true)
            precondition(reference.aspect == .original && !reference.centeredHUD)
            precondition(reference.dimensions == "640 × 448")
            for n in 1...4 {
                let wide = Picture(classic: false, requested: n, antialias: false,
                                   aspect: aspect, centerHUD: true)
                precondition(wide.centeredHUD == (index != 0))
                precondition(wide.dimensions == "\(widths[index] * n) × \(448 * n)")
                precondition(wide.lines == n * 480)
            }
        }
        var counter = FrameSample()
        precondition(counter.observe(count: 0, now: 10) == nil)
        precondition(counter.observe(count: 30, now: 10.5) == 60)
        precondition(counter.observe(count: 30, now: 11) == 0)
        precondition(counter.observe(count: 1, now: 12) == nil)
        precondition(counter.observe(count: 2, now: 12) == nil)
    }
}
