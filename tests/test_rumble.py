"""Test game-to-display delivery and controller playback without a device."""

from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

SIGNAL = r"""
#include "PadMotor.hpp"
#include "Stick.hpp"
#include <cassert>
#include <initializer_list>

int main() {
    PadMotor pad;
    assert(pad.snapshot() == 0);
    pad.set(1);
    const auto first = pad.snapshot();
    for (int i = 0; i < 120; ++i) pad.set(1);
    assert(pad.snapshot() == first);
    pad.set(0);
    pad.set(1);
    assert(pad.command() == 1 && pad.snapshot() != first);
    pad.set(2);
    assert(pad.command() == 2);
    pad.set(0);
    assert(pad.command() == 0);

    stick::Tuning settings;
    assert(settings.get(stick::Rumble) == 50);
    for (int gain : {0, 25, 50, 75, 100}) {
        settings.set(stick::Rumble, gain);
        assert(settings.get(stick::Rumble) == gain);
        float pitch = 1.5f, yaw = -2;
        settings.apply(true, true, 45, 32, pitch, yaw);
        assert(pitch == 1.5f && yaw == -2);
    }
    settings.set(stick::Rumble, -1);
    assert(settings.get(stick::Rumble) == 0);
    settings.set(stick::Rumble, 74);
    assert(settings.get(stick::Rumble) == 75);
    settings.set(stick::Rumble, 300);
    assert(settings.get(stick::Rumble) == 100);
}
"""


class RumbleTests(unittest.TestCase):
    def test_motor_transitions_and_strength(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "signal"
            subprocess.run(
                ["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I", ROOT / "apple",
                 "-x", "c++", "-", "-o", exe],
                input=SIGNAL, text=True, check=True,
            )
            subprocess.run([exe], check=True)

    def test_playback_with_synthetic_motor(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "playback"
            subprocess.run(
                ["swiftc", "-parse-as-library", "-O", ROOT / "apple/Rumble.swift",
                 ROOT / "tests/test_rumble.swift", "-o", exe],
                check=True,
            )
            subprocess.run([exe], check=True)
