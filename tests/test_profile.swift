import Foundation

@main
enum ProfileCheck {
    static func main() {
        for requested in 0...5 {
            let classic = Picture(classic: true, requested: requested, antialias: true)
            precondition(classic.dimensions == "640 × 448" && classic.lines == 480 && classic.samples == 1)
            let enhanced = Picture(classic: false, requested: requested, antialias: true)
            let valid = (1...4).contains(requested) ? requested : 3
            precondition(enhanced.lines == valid * 480 && enhanced.samples == 4)
            precondition(enhanced.dimensions == "\(valid * 640) × \(valid * 448)")
        }
        let defaults = Picture(classic: false, requested: 0, antialias: false)
        precondition(defaults.scale == 3 && defaults.samples == 1)
        var counter = FrameSample()
        precondition(counter.observe(count: 0, now: 10) == nil)
        precondition(counter.observe(count: 30, now: 10.5) == 60)
        precondition(counter.observe(count: 30, now: 11) == 0)
        precondition(counter.observe(count: 1, now: 12) == nil)
        precondition(counter.observe(count: 2, now: 12) == nil)
    }
}
