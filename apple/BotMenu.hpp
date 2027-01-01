#pragma once
#include <atomic>

// Shared by the AppKit and game threads. Only an uninterrupted visit to
// the desk can produce a request. Never carry a click into another menu.
namespace duel {
class Menu {
    enum class State { Closed, Solo, Group, Bots, Local };
    std::atomic<State> state{State::Closed};
    std::atomic<bool> setup{false};
    std::atomic<bool> localPorts{false};
    std::atomic<int> sound{-1};

public:
    bool available() const { return state.load() == State::Solo; }
    bool inLocal() const { return localPorts.load(); }
    bool atDesk() const {
        State current = state.load();
        return current == State::Solo || current == State::Group;
    }
    void openSetup() { setup.store(true); }
    bool takeSetup() { return setup.exchange(false); }
    // Keep the latest cue if the pointer crosses multiple rows in one frame.
    void cue(int id) { if (id >= 0 && id <= 2 && atDesk()) sound.store(id); }
    int takeSound() { return sound.exchange(-1); }
    void request(bool local = false) {
        State current = state.load();
        if (current == State::Solo || (local && current == State::Group))
            state.compare_exchange_strong(current, local ? State::Local : State::Bots);
    }
    bool poll(bool desk, bool solo, bool& local) {
        if (!desk) {
            state.store(State::Closed);
            setup.store(false);
            sound.store(-1);
            return false;
        }
        State current = state.load();
        do {
            local = current == State::Local;
            bool launch = local || (solo && current == State::Bots);
            State next = launch ? State::Closed : (solo ? State::Solo : State::Group);
            if (current == next || state.compare_exchange_strong(current, next)) {
                // Remain split through native lobby pages and level reboots.
                // A return to the desk restores Mac's usual shared input.
                localPorts.store(local);
                return launch;
            }
        } while (true);
    }
};
} // namespace duel
