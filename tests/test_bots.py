"""Check bot input gates, target selection and steering in a synthetic street layout."""

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHECK = r"""
#include "BotBrain.hpp"
#include "BotArena.hpp"
#include "BotMenu.hpp"
#include "BotTower.hpp"
#include <cassert>
#include <cstring>

// Minimal game surface for the production shell adapter.
static bool enhanced, desk, g_bInMultiplayerMode;
static int g_NumPlayers;
struct CDeviceManager {
    bool ports[4];
    bool IsReady(int p) { return ports[p]; }
} g_inputMgr;
static duel::Menu menu;
extern "C" bool EnhancedMissionEnabled() { return enhanced; }
extern "C" bool EnhancedPollDuel(bool desk, bool solo, bool* local) {
    return menu.poll(desk, solo, *local);
}
extern "C" int EnhancedTakeDuelSound() { return menu.takeSound(); }
static int localEntries, cue = -1;
void EnhancedOpenLocalMultiplayer() { ++localEntries; }
static int characters[4] = {5, 9, 12, 3};
static int botCount = 1;
static int chosenStage = 1, chosenSet = 4;
extern "C" int EnhancedDuelStage() { return chosenStage; }
extern "C" int EnhancedDuelWeapons() { return chosenSet; }
extern "C" int EnhancedDuelBotCount() { return botCount; }
extern "C" int EnhancedDuelCharacter(int port) { return characters[port]; }
static int minutes = 10, kills = 15;
extern "C" int EnhancedDuelMinutes() { return minutes; }
extern "C" int EnhancedDuelKills() { return kills; }
bool EnhancedAtDesk() { return desk; }
struct Shell {
    int m_mpControllerPort[4], m_mpEnabled, m_mpMission, m_mpStage;
    struct { char m_name[11]; int m_rumble, m_character; } m_players[4];
    int saved, closed, limit, frags;
    void PlayShellSound(int id) { cue = id; }
    void SaveData() { assert(!m_mpEnabled && !closed); ++saved; }
    void TurnShellOff() { ++closed; }
    void Save_ActiveWindowsFromIStudio(int* a) {
        for (int i=0; i<4; ++i) assert(a[i] == (i <= botCount));
    }
    void SetupMultiPlayerLevelSettings(int* s) {
        assert(s[0] == chosenSet && s[1] == chosenStage);
        m_mpStage = s[1]; limit = s[2]; frags = s[3];
    }
} g_Shell;
void ResetMPSetup(Shell* s) {
    assert(s->saved);
    s->m_mpMission = 7;
    s->m_players[1].m_character = 1;
}
#include "BotMatch.hpp"

int main() {
    using namespace duel;
    g_inputMgr.ports[0] = desk = true;
    EnhancedDuelMenu();
    menu.request();
    EnhancedDuelMenu();
    assert(!menu.available() && !EnhancedDuelStarted() && !g_Shell.saved); // Classic
    enhanced = true;
    g_inputMgr.ports[1] = true;
    EnhancedDuelMenu();
    assert(!menu.available() && menu.atDesk()); // Local only with an occupied slot.
    menu.openSetup();
    assert(menu.takeSetup() && !menu.takeSetup());
    menu.cue(1);
    menu.request();
    EnhancedDuelMenu();
    assert(cue == 1 && menu.atDesk() && !g_Shell.saved);
    menu.request(true);
    EnhancedDuelMenu();
    assert(localEntries == 1 && menu.inLocal() && !menu.atDesk() && !g_Shell.saved);
    desk = false;
    EnhancedDuelMenu();
    assert(menu.inLocal());
    desk = true;
    g_inputMgr.ports[1] = false;
    EnhancedDuelMenu();
    assert(menu.available() && !menu.inLocal());
    menu.request();
    g_inputMgr.ports[2] = true;
    EnhancedDuelMenu();
    assert(!menu.available() && !g_Shell.saved); // Pad connected during Start.
    g_inputMgr.ports[2] = false;
    EnhancedDuelMenu();
    menu.cue(0);
    menu.openSetup();
    menu.request();
    desk = false;
    EnhancedDuelMenu();
    assert(!menu.takeSetup() && menu.takeSound() == -1 && cue == 1);
    desk = true;
    EnhancedDuelMenu();
    assert(menu.available() && !g_Shell.saved); // Lost desk focus cancels a click.
    g_bInMultiplayerMode = true;
    g_NumPlayers = 2;
    g_Shell.m_mpMission = 7;
    g_Shell.m_mpStage = 1;
    g_Shell.m_mpControllerPort[1] = 1;
    g_Shell.m_mpEnabled = 1;
    assert(!EnhancedDuelPort()); // Ordinary multiplayer on this very map.
    g_Shell.m_mpEnabled = 0;
    menu.request();
    menu.request();
    EnhancedDuelMenu();
    assert(!menu.available() && g_Shell.closed == 1 && EnhancedDuelPort());
    assert(!strcmp(g_Shell.m_players[1].m_name, "BOT 1"));
    assert(!EnhancedBotPort(0) && EnhancedBotPort(1) && !EnhancedBotPort(2));
    assert(g_Shell.m_players[0].m_character == 5 && g_Shell.m_players[1].m_character == 9);
    assert(g_Shell.limit == 10 && g_Shell.frags == 15);
    g_Shell.m_mpStage = 2;
    assert(!EnhancedDuelPort());
    g_Shell.m_mpStage = 1;
    g_NumPlayers = 3;
    assert(!EnhancedDuelPort());
    g_NumPlayers = 2;
    g_Shell.m_mpControllerPort[1] = 2;
    assert(!EnhancedDuelPort());
    g_Shell.m_mpControllerPort[1] = 1;
    g_bInMultiplayerMode = false;
    assert(!EnhancedDuelPort());

    // A new game waits for a device and an explicit Start Match.
    started = false;
    g_Shell = {};
    g_inputMgr.ports[0] = false;
    EnhancedDuelMenu();
    assert(!EnhancedDuelStarted() && !menu.available());
    g_inputMgr.ports[0] = true;
    desk = false;
    EnhancedDuelMenu();
    assert(!EnhancedDuelStarted());
    desk = true;
    EnhancedDuelMenu();
    assert(menu.available() && !EnhancedDuelStarted());
    characters[0] = -1;
    characters[1] = 20;
    minutes = -1;
    kills = 999;
    menu.request();
    EnhancedDuelMenu();
    assert(EnhancedDuelStarted() && !menu.available() && g_Shell.saved == 1);
    assert(!EnhancedDuelPort()); // Level still loading.
    assert(g_Shell.m_players[0].m_character == 0 && g_Shell.m_players[1].m_character == 1);
    assert(g_Shell.limit == 5 && g_Shell.frags == 5);

    for (int n : {2, 3}) {
        started = false;
        g_Shell = {};
        botCount = n;
        g_NumPlayers = n + 1;
        g_bInMultiplayerMode = true;
        g_inputMgr.ports[n] = true;
        EnhancedDuelMenu();
        assert(!menu.available());
        g_inputMgr.ports[n] = false;
        EnhancedDuelMenu();
        menu.request();
        EnhancedDuelMenu();
        assert(EnhancedDuelPort() && !EnhancedBotPort(0));
        botCount = 1; // A later menu selection cannot change a running match.
        for (int i=1; i<=n; ++i) {
            assert(EnhancedBotPort(i) && !g_Shell.m_players[i].m_rumble);
            if (i > 1) assert(g_Shell.m_players[i].m_character == characters[i]);
        }
        assert(!EnhancedBotPort(n+1));
        g_Shell.m_mpControllerPort[n] = -1;
        assert(!EnhancedBotPort(1) && !EnhancedBotPort(n));
    }

    for (int m = 0; m <= 9; ++m) for (int w = 0; w <= 12; ++w) {
        g_Shell = {};
        started = false;
        chosenStage = m;
        chosenSet = w;
        botCount = 3;
        EnhancedDuelMenu();
        menu.request();
        EnhancedDuelMenu();
        if (m < 1 || m > 8 || w < 1 || w > 11) {
            assert(!g_Shell.saved && !EnhancedDuelStarted());
            continue;
        }
        chosenStage = 1;
        assert(EnhancedBotPort(3) && g_Shell.m_mpStage == m);
        ++g_Shell.m_mpStage;
        assert(!EnhancedDuelPort());
    }

    // Two overlapping platforms. A verified drop leads to the lower one,
    // never back up. The two agents must keep separate routes.
    auto* arena = new Arena{};
    auto platforms = [](Point p, float prior, float& z) {
        z = prior > 1 ? 3 : 0;
        return p.x >= 5 && p.x <= (z ? 10 : 16) && p.y >= 7 && p.y <= 9 && fabsf(z-prior) <= .42f;
    };
    arena->seed({6,8}, 4.5f, platforms);
    arena->seed({15,8}, 1, platforms);
    while (!arena->scan(5, platforms)) {}
    assert(arena->at(arena->cell({6,8}), 3, .1f) != arena->at(arena->cell({6,8}), 0, .1f));
    ArenaRoute high(*arena), low(*arena);
    high.locate({6,8}, 3);
    low.locate({6,8}, 0);
    high.route({16,8});
    assert(!high.landing && !high.walkable({6,8}, {12,8}));
    arena->findExits([](Point a, float, Point b, float) { return a.x == 10 && b.x > 10; });
    high.route({16,8});
    low.route({16,8});
    assert(high.landing && !low.landing && high.goal != low.goal);
    high.locate({10,8}, 3);
    assert(high.steer({10,8}).x > 10 && low.walkable({6,8}, {12,8}));
    high.locate({11,8}, 0);
    assert(!high.goal);

    // A sighting identifies the correct floor. A radar dot over two
    // decks needs a search. Reroute if the closer ladder is occupied.
    Ladder rung{};
    int16_t cylinder[] = {1, 8, 56, -6};
    assert(!rung.setup(4, 1, {8,8}, 0, cylinder, platforms)); // No ladder on 7_4.
    assert(!rung.setup(6, 2, {15,8}, 0, cylinder, platforms)); // Missing landing.
    for (float x : {6.5f, 9.f}) {
        assert(rung.setup(6, 2, {x,8}, 0, cylinder, platforms));
        arena->addLadder(rung, platforms);
    }
    assert(arena->ladderCount == 2);
    const auto& first = arena->ladders[0];
    const auto& second = arena->ladders[1];
    low.locate(first.entry[0], 0);
    low.route(low.point(first.node[0]));
    assert(low.goal == first.node[0]);
    low.route(low.point(first.node[0]));
    assert(arena->nodes[low.goal].z == 3 && low.crossing(low.here));
    assert(low.steer(first.entry[0]).x == low.point(first.node[0]).x);
    low.seenZ = 3;
    low.seenUntil = 20;
    low.blocked[0] = 5;
    low.route(first.entry[1]);
    assert(!low.crossing(low.here) && low.crossing(second.node[0]));
    low.clock = 6;
    low.route(first.entry[1]);
    assert(low.crossing(low.here));
    assert(!low.stalled({5,8}, true));
    low.clock += 3.1f;
    assert(low.stalled({5.7f,8}, true));
    assert(!low.stalled({5.7f,8}, false));

    Ride ride{};
    ride.start(0, 1, .4f);
    ride.step(first,first.entry[0],.4f,3.1f,true,false,true);
    assert(ride.failed && ride.phase == Ride::Idle);
    ride.start(0, 1, .4f);
    ride.step(first,first.lane,.4f,.02f,true,true,false);
    assert(ride.phase == Ride::Travel);
    assert(ride.step(first,first.lane,1.3f,.02f,true,true,false).forward == 1);
    for (int i=0; i<13; ++i) ride.step(first,first.lane,1.3f,.1f,true,true,false);
    assert(ride.failed && ride.to == 0); // Blocked above, return to the bottom.
    ride.step(first,first.lane,.52f,.02f,true,true,false);
    assert(ride.phase == Ride::Leave);
    ride.step(first,first.entry[0],.4f,.02f,true,false,true);
    assert(ride.phase == Ride::Idle);
    delete arena;

    // No diagonal crossing without a clearance check. Once committed,
    // keep aiming at the far side even when the nearest cell changes.
    auto* gap = new Arena{};
    auto nearSide = gap->add(gap->cell({6,6}), 0);
    auto farSide = gap->add(gap->cell({6.5f,7.5f}), 0);
    gap->add(gap->cell({6,6.5f}), 0);
    gap->findPassages([](Point, float, Point, float) { return false; });
    assert(!gap->passage[nearSide]);
    gap->findPassages([](Point, float, Point, float) { return true; });
    assert(gap->passage[nearSide] == farSide && gap->passage[farSide] == nearSide);
    ArenaRoute passage(*gap);
    passage.locate({6,6}, 0);
    passage.route({6.5f,7.5f});
    passage.locate({6,6}, 0);
    passage.locate({6,6.5f}, 0);
    assert(passage.doorway == farSide && passage.steer({6,6.5f}).y == 7.5f);
    passage.locate({6.5f,7.5f}, 0);
    assert(!passage.doorway);
    delete gap;

    Brain thrower{};
    assert(!thrower.throwGrenade(.016f, -1, 2, true));
    assert(thrower.throwGrenade(.016f, -1, 10, true));
    assert(thrower.throwGrenade(.016f, 30, 10, false));
    assert(!thrower.throwGrenade(.016f, 48, 10, false));
    assert(!thrower.throwGrenade(.016f, -1, 10, true));

    Opponents foes{2};
    foes.consider(0, 2, 0, false, true);
    foes.consider(2, 6, 0, false, true);
    assert(foes.pick(true) == 2 && foes.pick(false) == 0 && foes.sight < 0);
    foes.consider(3, 15, .1f, true, true);
    assert(foes.pick(true) == 3); // A visible bot beats even a nearby radar dot.
    Opponents aim{3};
    aim.consider(0, 9, 0, true, true);
    aim.consider(3, 10, 0, true, true);
    assert(aim.pick(false) == 3); // Keep tracking a comparable target.
    aim.consider(1, 3, 0, true, true);
    assert(aim.pick(false) == 1);
    Opponents lost{2};
    lost.consider(0, 4, 0, false, false);
    assert(lost.pick(true) == -1); // No radar and previous opponent died.

    Streets map{};
    Point start{-2,0}, end{2,0};
    map.start({}, start, 0);
    auto sample = [](Point p, float, float& z) {
        z = p.y < -1 ? 1 : 0; // impassable ledge
        return fabsf(p.x) < 3 && fabsf(p.y) < 3 && (p.x != 0 || p.y >= 1);
    };
    assert(!map.scan(1, sample) && map.scanned == 1);
    while (!map.scan(3, sample)) {}
    assert(!map.open[map.cell({0,0})] && !map.open[map.cell({-1,-2})]);
    map.route(end);
    // Getting close to an intermediate steering point must not stop travel.
    auto bend = map.steer(start);
    assert(!map.arrived(bend) && map.arrived(end));
    int index = map.cell(start);
    for (int i=0; i<map.count && index != map.goal; ++i) {
        int next = map.next[index];
        assert(next && map.open[next]);
        assert((map.center(index)-map.center(next)).length() == Streets::spacing);
        index = next;
    }
    assert(index == map.cell(end));
    assert(map.nearest({-500, 200}) && !map.cell({NAN, 0}));
    assert(map.walkable(start, {-2, 2}));
    assert(!map.walkable(start, end)); // A clear destination behind a wall.
    assert(!map.walkable({-.5f, .5f}, {0, 1})); // No diagonal corner cutting.
    assert(!map.walkable(start, {-2, -2}));
    assert(!map.walkable(start, {NAN, 0}));

    Cover c{};
    Point threat{5,0};
    assert(!c.find(map, start, threat, [](Point, bool torso) { return !torso; }));
    assert(!c.find(map, start, threat, [](Point p, bool) { return p.x > 0; }));
    assert(c.find(map, start, threat, [](Point p, bool) { return p.y > 1; }));
    assert(c.hide.y > 1 && c.edge.y <= 1 && map.walkable(c.edge, c.hide));
    c.update(.1f, c.hide, false, false, .4f);
    assert(c.phase == Cover::Hold);
    c.update(1.f, c.hide, false, true, .4f);
    assert(c.phase == Cover::Hold);
    c.update(.1f, c.hide, false, false, .4f);
    assert(c.phase == Cover::Peek);
    c.update(.1f, c.edge, true, false, .4f);
    assert(c.phase == Cover::Exposed && c.cooldown > 0);

    Tower t{};
    auto platform = [](Point p, float prior, float& z) {
        z = prior;
        return p.length() < 4;
    };
    t.start({}, map, platform);
    while (!t.scan(platform)) {}
    assert(t.levels == 3 && t.floorAt({0,0}, t.feet[2] + .4f) == 2);
    assert(t.floorAt({10,0}, t.feet[2] + .4f) == 0);
    for (int i = 1; i <= 3; ++i) {
        auto& deck = t.deck(i);
        deck.route(t.entry(i));
        assert(deck.arrived(t.entry(i)) && deck.floor[deck.goal] == t.feet[i]);
    }
    Climb climb{};
    climb.begin(3);
    auto mount = climb.step(t, t.entry(0), .4f, .02f, false, true);
    assert(mount.strafe == -1 && mount.pitch > 0);
    auto up = climb.step(t, {}, 3, .02f, true, false);
    assert(up.forward == 1 && up.pitch > 0 && up.face.x == 1);
    auto out = climb.step(t, {}, 13, .02f, false, false);
    assert(out.strafe == 1);
    climb.step(t, t.entry(3), t.feet[3] + .4f, .02f, false, true);
    assert(climb.phase == Climb::Walking && climb.level == 3);
    climb.begin(0);
    auto down = climb.step(t, {}, 9, .02f, true, false);
    assert(down.forward == 1 && down.pitch < 0);
    climb.step(t, t.entry(0), .4f, .02f, false, true);
    assert(climb.phase == Climb::Walking && !climb.level);
    climb.begin(1);
    climb.step(t, {}, .4f, 3, false, true);
    assert(climb.phase == Climb::Walking && climb.cooldown > 0);

    // The radar point stays behind cover. After scanning, try a different
    // angle, then immediately stop the search on actual visual contact.
    Brain search{};
    for (int n=0; n<95; ++n)
        search.seek(map, start, &start, 1, 1.f/60, false, true, start);
    assert(!map.arrived(start) && map.arrived({1, 0}));
    search.seek(map, start, &start, 1, 1.f/60, true, true, end);
    assert(search.target.x == end.x && search.searching == 0);

    Brain mover{};
    mover.contact = .2f;
    assert(mover.approach(map, start, {0,1}, 25, 0));
    assert(!mover.approach(map, start, {0,1}, 5, 0));
    assert(!mover.approach(map, {-1,0}, {1,0}, 25, 0));
    assert(!mover.approach(map, start, {0,1}, 25, 1));
    auto leftOnly = [](int side, float distance) { return side < 0 && distance > 1; };
    mover.decisions.state = 1536; // First roll passes the SMG strafe check.
    assert(mover.sidestep(.02f, true, 0, false, leftOnly) == -1);
    auto blocked = [](int, float) { return false; };
    assert(!mover.sidestep(.02f, true, 0, false, blocked)); // Ledge ahead.
    assert(!mover.sidestep(.02f, false, 0, false, leftOnly));
    assert(!mover.sidestep(.02f, true, 0, false, blocked));
    mover.contact = .6f;
    mover.firing = true;
    assert(mover.inBurst() && !mover.approach(map, start, {0,1}, 25, 0));
    mover.preferredRange = idealRange(14);
    assert(!mover.sidestep(.3f, true, 0, false, leftOnly));
    assert(mover.sidestep(.02f, true, 0, true, leftOnly) == -1);
    Brain b{};
    b.target = end;
    for (int n=0; n<48; ++n) b.recover(map, start, 1.f/60, true);
    assert(b.retries == 1 && b.escape > 0 && map.next[map.cell(start)]);
    assert(b.recover(map, start, .01f, true) != 0);
    assert(radar({}, {100,0}).x == 50);
    assert(clampTurn(-2, .1f) == -.1f);
    auto near = [](float a, float b) { return fabsf(a-b) < .0001f; };
    Skill normal = difficulty(1);
    assert(difficulty(-1).accuracy == normal.accuracy && difficulty(4).accuracy == normal.accuracy);
    assert(near(normal.offset(0), 5) && near(normal.offset(2), -2.1325f));
    assert(near(normal.offset(4), .42f) && near(normal.offset(4.1f), normal.offset(2.1f)));
    assert(near(normal.offset(6), normal.offset(4)) && near(difficulty(3).offset(1), .342f));
    assert(near(normal.duration(true, 0, 6), .3465f));
    assert(near(normal.duration(false, 1, 6), 1.f));
    assert(near(normal.moveTime(1), 3.4f) && near(normal.restTime(0), 1.6f));
    assert(!normal.strafe(.5f, idealRange(20)) && normal.strafe(.5f, idealRange(29)));
    assert(!normal.chase(.9f, 1, 1) && normal.chase(.1f, .9f, 30));
    assert(near(normal.retreatHealth(), .325f) && difficulty(3).retreatHealth() == 0);
    for (float dt : {1.f/60, 1.f/30}) {
        // At close range both players must stay still for the aim bonus.
        Brain tracker{};
        tracker.observe(dt, {}, {20,0}, 1, 5);
        tracker.contact = tracker.still = 6.5f;
        tracker.observe(dt, {}, {20,0}, 1, 5);
        float raw = normal.offset(tracker.contact);
        assert(near(tracker.aim.y, .25f * raw));
        // The same speeds must give the same penalties at both update rates.
        tracker.observe(dt, {1.5f*dt,0}, {20 + 3*dt,0}, 1, 5);
        assert(tracker.still == 0 && near(tracker.aim.y, raw * 1.25f * 1.5f));
        tracker.loseSight();
        tracker.observe(dt, {}, {30,0}, 1, 5);
        tracker.contact = tracker.still = 6.5f;
        tracker.observe(dt, {}, {30,0}, 1, 5);
        assert(near(tracker.aim.y, raw));

        float previousTime = 10, previousAim = 10;
        for (int level : {0, 1, 2, 3}) {
            Brain duelBot{};
            duelBot.skill = difficulty(level);
            duelBot.observe(dt, {}, {30,0}, 1, 5);
            assert(duelBot.aim.y < previousAim && duelBot.aim.x == 30);
            previousAim = duelBot.aim.y;
            auto rolls = duelBot.decisions;
            float wait = duelBot.skill.duration(false, rolls.roll(), 6);
            int tick = 0;
            while (!duelBot.fire(dt, true, 0, 0, 10, 6)) assert(++tick < 180);
            assert(duelBot.contact < previousTime);
            assert(duelBot.contact >= wait - .0001f && duelBot.contact <= wait + dt + .0001f);
            previousTime = duelBot.contact;
            duelBot.observe(dt, {}, {30 + dt * 3, 0}, 2, 5);
            assert(near(duelBot.aim.x, 30 + dt*3 + .05f*(1 + (30 + dt*3)/5)));
            assert(!duelBot.fire(dt, true, 1, 0, 10, 6));
            assert(!duelBot.fire(dt, true, 0, 1, 10, 6));
            assert(!duelBot.fire(dt, false, 0, 0, 10, 6));
            assert(!duelBot.inBurst() && !duelBot.fired);
            duelBot.observe(dt, {}, {3,0}, 2, 5);
            assert(duelBot.aim.x == 3 && duelBot.aimZ == 2 &&
                   near(duelBot.aim.y, fminf(1.5f, .3f * previousAim)));
            assert(!duelBot.fire(dt, true, 0, 0, 10, 6));
        }
        Brain ai{};
        ai.fire(dt, true, 0, 0, 10, 6);
        ai.seek(map, start, &start, 1, dt, true, true, end);
        ai.seek(map, start, &start, 1, dt, false, false, {9,9});
        assert(ai.target.x == end.x); // Keeps only last sighting.
        ai.fire(dt, false, 0, 0, 10, 6);
        ai.seek(map, start, &start, 1, 3, false, false, {9,9});
        assert(ai.target.x == start.x && !ai.tracking);
    }
}
"""


class BotTests(unittest.TestCase):
    def test_duel_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "setup"
            subprocess.run(
                ["swiftc", "apple/BotSetup.swift", "tests/test_bot_setup.swift", "-o", exe],
                cwd=ROOT, check=True,
            )
            subprocess.run([exe], check=True)

    def test_slot_search_and_combat(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "bot"
            subprocess.run(
                ["c++", "-std=c++14", "-Wall", "-Wextra", "-Werror", "-Iapple",
                 "-x", "c++", "-", "-o", exe],
                cwd=ROOT, input=CHECK, text=True, check=True,
            )
            subprocess.run([exe], check=True)


if __name__ == "__main__":
    unittest.main()
