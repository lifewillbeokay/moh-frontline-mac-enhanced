"""Deliver game motor changes to the Mac main thread without changing game input."""

from interaction import BRIDGE, MAC


def integrate_rumble(edit, files, root):
    pad = "platform/src/pad.cpp"
    files["platform/src/PadMotor.hpp"] = (root / "apple/PadMotor.hpp").read_text()
    edit(pad, '#include "pad_internal.h"', '#include "pad_internal.h"\n#include "PadMotor.hpp"')
    edit(pad, "u32 g_motor[4];", "PadMotor g_motor[4];")
    edit(pad, "g_motor[chan] = command;", "g_motor[chan].set(command);")
    edit(pad, "for (u32& motor : g_motor)", "for (auto& motor : g_motor)")
    edit(pad, "        motor = PAD_MOTOR_STOP;", "        motor.set(PAD_MOTOR_STOP);")
    edit(
        pad,
        "uint32_t frontline::GetPadMotor(int port) { return g_motor[port]; }",
        """uint32_t frontline::GetPadMotor(int port) { return g_motor[port].command(); }
extern "C" uint64_t EnhancedMotorSnapshot(int port) {
    return port >= 0 && port < 4 ? g_motor[port].snapshot() : 0;
}""",
    )
    edit(BRIDGE, "bool FrontlineRumble(int port);",
         "bool FrontlineRumble(int port);\nuint64_t EnhancedMotorSnapshot(int port);")

    files[MAC + "Rumble.swift"] = (root / "apple/Rumble.swift").read_text()
    edit("apps/macos/CMakeLists.txt", "    Sources/Renderer.swift",
         "    Sources/Renderer.swift\n    Sources/Rumble.swift")
    controllers = "apps/shared/Controllers.swift"
    edit(controllers, "import CoreHaptics\n", "import Foundation\n")
    # The pinned file ends with the old, private advanced player.
    src = files[controllers]
    marker = "/// One port's rumble:"
    if src.count(marker) != 1 or "engine.makeAdvancedPlayer(with: pattern)" not in src:
        raise ValueError("Unexpected controller implementation")
    files[controllers] = src[:src.index(marker)].rstrip() + "\n"
    edit(
        controllers,
        "    private let rumbles =",
        """    private let synthetic = getenv("FE_SMOKE") != nil
    private let rumbles =""",
    )
    edit(
        controllers,
        """        if separatePorts {
            for port in 0..<4 {
                rumbles[port].run(!held && FrontlineRumble(Int32(port)), on: ports[port])
            }
        } else {
            rumbles[0].run(!held && FrontlineRumble(0), on: GCController.current)
        }""",
        """        if !synthetic {
            let allowed = !held && FrontlineIsPlaying()
            let frame = EnhancedFrameCount()
            let now = ProcessInfo.processInfo.systemUptime
            let gain = Profile.classic ? 100 : Int(EnhancedStickGet(5))
            let current = GCController.current
            for port in 0..<(separatePorts ? 4 : 1) {
                let pad = separatePorts ? ports[port] :
                    (gamepads.first { $0 === current } ?? gamepads.first)
                rumbles[port].update(pad, signal: EnhancedMotorSnapshot(Int32(port)),
                                     frame: frame, strength: gain, allowed: allowed, now: now)
            }
        }""",
    )
    edit(controllers, "            rumble.run(false, on: nil)", "            rumble.disconnect()")
