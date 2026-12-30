// Adapted from Rising Sun Enhanced's Rumble.hpp and ControllerHaptics.hpp.
// SPDX-License-Identifier: GPL-3.0-or-later
import CoreHaptics
import Foundation
import GameController

@MainActor
protocol MotorOutput: AnyObject {
    var ready: Bool { get }
    func start(gain: Float) -> Bool
    func stop()
}

// Only consume transitions from the game. A pause, lost device or stalled
// game drains the old command so it cannot replay when input comes back.
@MainActor
struct MotorGate {
    private var last: UInt64?
    private var frame: UInt64?
    private var progress = 0.0
    private var began = 0.0
    private var renewed = 0.0
    private var applied = 0

    private mutating func stop(_ output: MotorOutput) {
        if applied != 0 { output.stop() }
        applied = 0
    }

    mutating func update(signal: UInt64, frame: UInt64, now: Double,
                         strength: Int, allowed: Bool, output: MotorOutput) {
        if frame != self.frame {
            self.frame = frame
            progress = now
        }
        defer { last = signal }
        guard allowed, output.ready, strength > 0, now - progress < 0.25,
              let last, UInt32(truncatingIfNeeded: signal) == 1 else {
            stop(output)
            return
        }
        if signal != last {
            stop(output)
            began = now
        } else if applied == 0 {
            return
        }
        guard now - began < 20 else {
            stop(output)
            return
        }
        let gain = min(strength, 100)
        guard gain != applied || now - renewed >= 0.8 else { return }
        stop(output)
        if output.start(gain: Float(gain) / 100) {
            applied = gain
            renewed = now
        }
    }
}

@MainActor
final class Rumble: MotorOutput {
    private weak var controller: GCController?
    private var gate = MotorGate()
    private var engine: CHHapticEngine?
    private var player: CHHapticPatternPlayer?
    private(set) var ready = false
    private var retryAfter = 0.0
    private var generation: UInt64 = 0

    private func detach() {
        stop()
        ready = false
        generation &+= 1
        let previous = engine
        engine = nil
        previous?.stop()
    }

    private func failed(_ error: Error) {
        NSLog("Controller haptics failed: %@", error.localizedDescription)
        retryAfter = ProcessInfo.processInfo.systemUptime + 5
        detach()
    }

    private func connect(_ pad: GCController) {
        guard !pad.isSnapshot, let engine = pad.haptics?.createEngine(withLocality: .default) else { return }
        self.engine = engine
        // Late callbacks from an old engine must not tear down its replacement.
        let token = generation
        let invalidate: @Sendable () -> Void = { [weak self] in
            DispatchQueue.main.async {
                guard let self, self.generation == token else { return }
                self.detach()
            }
        }
        engine.resetHandler = invalidate
        engine.stoppedHandler = { @Sendable _ in invalidate() }
        engine.start { @Sendable [weak self] error in
            DispatchQueue.main.async {
                guard let self, self.generation == token else { return }
                if let error { self.failed(error) }
                else { self.ready = true }
            }
        }
    }

    func disconnect() {
        detach()
        gate = MotorGate()
        controller = nil
        retryAfter = 0
    }

    func update(_ pad: GCController?, signal: UInt64, frame: UInt64,
                strength: Int, allowed: Bool, now: Double) {
        if controller !== pad || (pad == nil && engine != nil) {
            disconnect()
            controller = pad
        }
        if let pad, allowed, strength > 0, engine == nil, now >= retryAfter {
            retryAfter = now + 5
            connect(pad)
        }
        gate.update(signal: signal, frame: frame, now: now, strength: strength,
                    allowed: allowed, output: self)
    }

    func start(gain: Float) -> Bool {
        guard ready, let engine else { return false }
        do {
            let intensity = CHHapticEventParameter(parameterID: .hapticIntensity, value: gain)
            // Basic players work on controllers that reject advanced sequences.
            // Bound the effect even if the application's display link stalls.
            let event = CHHapticEvent(eventType: .hapticContinuous, parameters: [intensity],
                                      relativeTime: 0, duration: 1)
            let pattern = try CHHapticPattern(events: [event], parameters: [])
            let player = try engine.makePlayer(with: pattern)
            try player.start(atTime: CHHapticTimeImmediate)
            self.player = player
            return true
        } catch {
            failed(error)
            return false
        }
    }

    func stop() {
        guard let player else { return }
        self.player = nil
        do { try player.stop(atTime: CHHapticTimeImmediate) }
        catch { failed(error) }
    }
}
