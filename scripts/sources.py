"""Exact edits to the pinned sources. Only changed files go in the overlay."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ".build/upstream"
APPLE = ROOT / "apple"
MAC = "apps/macos/Sources/"
GAME = "FrontlineDecompiled/src/game/"
BRIDGE = "apps/shared/Bridge/FrontlineBridge.h"
SETTINGS = "platform/src/settings.cpp"


def replace_once(text: str, before: str, after: str) -> str:
    if text.count(before) != 1:
        raise ValueError(f"Expected one occurrence of {before!r} in the pinned source")
    return text.replace(before, after)


class Sources(dict[str, str]):
    def __missing__(self, path: str) -> str:
        return (BASE / path).read_text()

    def install(self, folder: str, *names: str) -> None:
        for name in names:
            self[folder + name] = (APPLE / name).read_text()

    def edit(self, path: str, before: str, after: str) -> None:
        self[path] = replace_once(self[path], before, after)

    def before(self, path: str, anchor: str, text: str) -> None:
        self.edit(path, anchor, text + anchor)

    def after(self, path: str, anchor: str, text: str) -> None:
        self.edit(path, anchor, anchor + text)
