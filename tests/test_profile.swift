import Foundation

@main
enum ProfileCheck {
    static func main() {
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
                                      accelerate: metal, bodies: true)
                precondition(picture.persistentBodies == (!classic && metal))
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
