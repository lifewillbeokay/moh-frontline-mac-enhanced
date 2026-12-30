// Exercise the main-thread gate without opening a physical controller.
import Foundation

private func check(_ passed: Bool, line: Int = #line) {
    if !passed {
        print("Rumble check failed on line \(line)")
        exit(1)
    }
}

@MainActor
private final class Recorder: MotorOutput {
    var ready = true
    var fail = false
    var gains: [Float] = []
    var stops = 0
    var starts = 0

    func start(gain: Float) -> Bool {
        gains.append(gain)
        if !fail { starts += 1 }
        return !fail
    }

    func stop() { stops += 1 }
}

@main
struct RumbleTests {
    @MainActor static func main() {
        var gate = MotorGate()
        let motor = Recorder()
        var frame: UInt64 = 0
        func tick(_ signal: UInt64, _ now: Double, _ strength: Int = 50,
                  allowed: Bool = true, advance: Bool = true) {
            if advance { frame += 1 }
            gate.update(signal: signal, frame: frame, now: now, strength: strength,
                        allowed: allowed, output: motor)
        }
        let on: UInt64 = (1 << 32) | 1
        let off: UInt64 = 2 << 32
        let again: UInt64 = (3 << 32) | 1
        let hard: UInt64 = (4 << 32) | 2

        tick(0, 0)
        tick(on, 0.02)
        tick(on, 0.06)
        tick(off, 0.12)
        check(motor.gains == [0.5] && motor.stops == 1)
        tick(again, 0.14, 25)
        tick(on, 0.15, 25) // a stop and restart between polls
        tick(on, 0.16, 75)
        tick(on, 0.17, 100)
        tick(on, 0.18, 0)
        tick(on, 0.19, 50)
        check(motor.gains == [0.5, 0.25, 0.25, 0.75, 1] && motor.stops == 5)

        tick(hard, 0.20)
        tick(again, 0.21, allowed: false)
        tick(again, 0.22)
        check(motor.gains.count == 5)
        tick(off, 0.30)
        motor.fail = true
        tick(on, 0.31)
        motor.fail = false
        tick(on, 0.32)
        check(motor.gains.count == 6 && motor.stops == 5)
        motor.ready = false
        tick(again, 0.33)
        motor.ready = true
        tick(again, 0.34)
        check(motor.gains.count == 6)

        tick(off, 0.35)
        tick(on, 0.36)
        tick(hard, 0.37)
        check(motor.stops == 6)
        tick(again, 0.40)
        tick(again, 0.66, advance: false)
        tick(again, 0.67)
        check(motor.stops == 7 && motor.gains.count == 8)
        tick(hard, 0.68)
        tick(on, 1)
        tick(on, 1.79)
        check(motor.gains.count == 9)
        tick(on, 1.81)
        check(motor.gains.count == 10 && motor.stops == 8)
        for frame in 110...1300 { tick(on, Double(frame) / 60) }
        check(motor.starts == motor.stops)
        let count = motor.gains.count
        tick(on, 22)
        check(motor.gains.count == count)

        // 100 ms fire pulses retain their duration at 60 and 120 Hz.
        for rate in [60, 120] {
            let output = Recorder()
            var playback = MotorGate()
            for i in 0..<(rate * 120) {
                let phase = i % rate
                let level: UInt64 = (rate / 2..<(rate * 6 / 10)).contains(phase) ? on : off
                playback.update(signal: level, frame: UInt64(i * 60 / rate), now: Double(i) / Double(rate),
                                strength: 50, allowed: true, output: output)
                check(output.gains.count - output.stops == (level == on ? 1 : 0))
            }
            check(output.gains.count == 120 && output.stops == 120)
        }
    }
}
