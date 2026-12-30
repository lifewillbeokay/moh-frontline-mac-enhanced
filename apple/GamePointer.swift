// Keep menu events out of the gameplay mouse bindings, including the click
// that starts/resumes play. AppKit positions and bounds use the same points.
extension GameSurfaceView {
    private enum MenuAction: Int32 {
        case clear, move, choose, back, previous, next
    }

    private var menuActive: Bool {
        !Profile.classic && !captured && focused && !GameMenu.shared.visible && !FrontlineIsPlaying()
    }

    private func point(_ event: NSEvent, _ action: MenuAction) {
        let p = convert(event.locationInWindow, from: nil)
        let y = isFlipped ? p.y - bounds.minY : bounds.maxY - p.y
        EnhancedPointer(action.rawValue, Float(p.x - bounds.minX), Float(y),
                        Float(bounds.width), Float(bounds.height))
    }

    fileprivate func menuMouse(_ event: NSEvent, button: Int) {
        guard menuActive else {
            input?.mouseButton(button, down: true)
            return
        }
        point(event, button == 0 ? .choose : .back)
    }

    fileprivate func menuMotion(_ event: NSEvent) {
        if menuActive { point(event, .move) }
        else { input?.pointerMoved(event) }
    }

    fileprivate func menuWheel(_ event: NSEvent) {
        guard menuActive else {
            input?.scrolled(event)
            return
        }
        guard event.momentumPhase.isEmpty else { return }
        menuScroll += event.scrollingDeltaY / (event.hasPreciseScrollingDeltas ? 20 : 1)
        if abs(menuScroll) >= 1 {
            point(event, menuScroll > 0 ? .previous : .next)
            menuScroll = 0
        }
    }

    func clearMenuPointer() {
        menuScroll = 0
        EnhancedPointer(0, 0, 0, 0, 0)
    }
}
