// Included in scene.cpp. All world queries run on the game thread.
#pragma once
#include "BotBrain.hpp"
#include "BotArena.hpp"
#include "BotTower.hpp"
#include <cstring>
#include "game/propdat.h"
#include "game/mainloop.h"
#include "game/weapon.h"
#include "game/fiber.h"
#include "game/capsule.h"
#include "game/SClsnContact.h"
#include "game/BSGO_Basic.h"

extern "C" int EnhancedBotSkill(int);

namespace duel {
struct Agent {
    Streets* streets;
    ArenaRoute* route;
    Tower* tower;
    Brain brain;
    Climb climb;
    Ride ride;
    int opponent = -1;
    float scanning = 0, skipUntil[4] = {};

    void retarget(int slot) {
        if (slot == opponent) return;
        opponent = slot;
        scanning = 0;
        if (route) brain.retries = 0;
        brain.loseSight();
        brain.memory = brain.sampleIn = brain.searching = 0;
        brain.stepLeft = brain.stepCooldown = brain.checkIn = brain.escape = 0;
        brain.tracking = false;
        if (brain.cover.phase != Cover::Exposed) brain.cover.finish();
        climb.lastSeen = 0;
        climb.wait = 0;
        if (route) route->resetGoal();
        else streets->goal = 0;
    }
};
static Agent agents[4];
static Arena* arena;
static bool ready;
static Point starts[MAX_PLAYER_STARTS + 1];
static float startZ[MAX_PLAYER_STARTS];
static int numStarts;

static void begin(Agent& agent, Point bot, float z) {
    for (int i = 1; i < g_NumPlayers; ++i)
        agents[i].brain.decisions.state = 0x9e3779b9u * i;
    auto*& tower = agent.tower;
    Point low = bot, high = bot;
    for (int i = 0; i < g_pNumTriggers; ++i) {
        auto* d = g_pTriggerObjects[i].m_data;
        if (!d) continue;
        Point p{d->m_position[0], d->m_position[1]};
        if (g_Shell.m_mpStage == 1 && d->m_type == 5 && d->field_0x48 == 0x2070A66D && !tower) {
            tower = new Tower{};
            tower->shaft = p;
        }
        if (d->m_type != 2 || d->field_0x48 != 0x271BD574 || numStarts == MAX_PLAYER_STARTS) continue;
        startZ[numStarts] = d->m_position[2];
        starts[numStarts++] = p;
        low = {fminf(p.x, low.x), fminf(p.y, low.y)};
        high = {fmaxf(p.x, high.x), fmaxf(p.y, high.y)};
    }
    if (g_Shell.m_mpStage != 1) {
        arena = new Arena{};
        arena->origin = (low + high) * .5f - Point{Arena::width * .25f, Arena::width * .25f};
        return;
    }
    agent.streets = new Streets{};
    agent.streets->start((low + high) * .5f, bot, z - .4f);
}

// Static props and doors have volumes separate from the level mesh. Use
// the collision classes for a player (1) or a player bullet (3).
template<class Shape>
static bool clear(const IVolume& world, const Shape& shape, int actor) {
    CCollision hit;
    if (world.TestCollision(shape, hit, false) != CLSN_NONE) return false;
    for (auto* prop = g_scene.m_pFirstStatic; prop; prop = prop->m_pNextStatic) {
        int id = prop->GetCollisionId();
        if (id < 0 || id >= 29 || (prop->m_flags & 1)) continue;
        int index = id > actor ? actor + id * (id + 1) / 2 : id + actor * (actor + 1) / 2;
        int type = g_theCollisionTable[index];
        if (!type) continue;
        auto* volume = prop->GetWorldBoundingVolume((ISceneNode::EVolumeType)(type - 1));
        if (volume && volume->TestCollision(shape, hit, false) != CLSN_NONE) return false;
    }
    return true;
}

static bool ground(const IVolume& world, Point p, float prior, float& z) {
    const float reach = arena ? Arena::step + .03f : .36f;
    CVolFiber down(CVector3(p.x, p.y, prior + reach), CVector3(p.x, p.y, prior - reach));
    CCollision hit;
    hit.m_flags |= CLSN_FLAG_NEAREST;
    if (world.TestCollision(down, hit, true) != CLSN_TOUCHING || !hit.m_pContacts ||
        std::fabs(hit.m_pContacts->m_normal.z) < .642f) return false;
    z = hit.m_pContacts->m_point.z;
    // Reserve a little room around the player's .4 radius and 1.1 axis.
    // Raising the lower sphere lets the route cross curb edges.
    CVolCapsule body;
    body.m_radius = arena ? .41f : .44f;
    body.m_line.SetSE(CVector3(p.x, p.y, z + (arena ? .82f : .65f)), CVector3(p.x, p.y, z + 1.48f));
    return clear(world, body, 1);
}

static float turn(CPlayerObject& player, Point d) {
    auto* r = player.m_tm.m[0];
    auto* f = player.m_tm.m[1];
    return atan2f(d.x * r[0] + d.y * r[1], d.x * f[0] + d.y * f[1]);
}

static bool clearDrop(const IVolume& world, Point a, float top, Point b, float floor) {
    CVolCapsule body;
    body.m_radius = .41f;
    for (float z : {top + .53f, top + 1.48f}) {
        body.m_line.SetSE(CVector3(a.x, a.y, z), CVector3(b.x, b.y, z));
        if (!clear(world, body, 1)) return false;
    }
    body.m_line.SetSE(CVector3(b.x, b.y, top + 1.48f), CVector3(b.x, b.y, floor + .48f));
    return clear(world, body, 1);
}

template<class Map>
static void useCover(Map& map, Brain& brain, const IVolume& world, CPlayerObject& bot,
                     Point pos, const CVector3& threat, float dt, bool visible,
                     bool reload, bool lowAmmo) {
    auto& cover = brain.cover;
    auto* script = bot.GetScriptObject();
    auto* hp = script && script->m_gameObject ? (int*)script->m_gameObject->GetScriptData() : nullptr;
    bool hurt = hp && *hp < cover.health;
    cover.health = hp ? *hp : 0;
    cover.update(dt, pos, visible, reload || lowAmmo, .48f);
    if (!visible || !bot.m_onGround || cover.phase != Cover::Exposed ||
        cover.cooldown > 0 || brain.contact < .12f) return;
    // Rising Sun rolls 32 in 4096 on alternate 60 Hz updates for a
    // low-health retreat. Here the destination is a checked cover point.
    int full = g_Shell.field_0x143C[bot.m_controllerPort];
    bool retreat = hp && *hp < full * brain.skill.retreatHealth() &&
                   brain.decisions.roll() < 1 - powf(1 - 32.f / 4096, dt * 30);
    if (!hurt && !retreat && !lowAmmo && !reload &&
        (!brain.fired || brain.contact < 1.6f || brain.inBurst())) return;
    cover.cooldown = .65f;
    cover.find(map, pos, brain.target, [&](Point p, bool torso) {
        float z = map.heightAt(p) + (torso ? .95f : 1.75f);
        return !clear(world, CVolFiber(threat, CVector3(p.x, p.y, z)), 3);
    });
}

// Search vertically only after investigating the radar bearing at street
// level. Radar has no height channel. A sighting can identify a specific deck.
static bool navigateTower(Agent& agent, CPlayerObject& bot, NativeInput& input,
                          Point pos, float z, float dt, bool visible, float seenZ) {
    auto& t = *agent.tower;
    auto& brain = agent.brain;
    auto& climb = agent.climb;
    auto* streets = agent.streets;
    climb.cooldown -= dt;
    if (climb.phase == Climb::Walking) {
        if (bot.m_onGround) climb.level = t.floorAt(pos,z);
        if (bot.m_climbing) {
            climb.begin(climb.level ? 0 : 1);
        } else if (visible) {
            climb.lastSeen = t.floorAt(brain.target, seenZ);
            climb.wait = 0;
            return false;
        } else {
            bool near = (brain.target - t.shaft).length() < 4.2f;
            int known = brain.memory > 0 ? climb.lastSeen : 0;
            int here = climb.level;
            if (!here) {
                if (!near || climb.cooldown > 0) {
                    climb.wait = 0;
                    return false;
                }
                Point base = t.entry(0);
                if (streets->goal != streets->cell(base)) streets->route(base);
                if (!streets->arrived(pos)) return false;
                climb.wait += dt;
                if (climb.wait < .9f && !known) return false;
                climb.begin(known ? known : 1);
            } else {
                auto& map = t.deck(here);
                climb.wait += dt;
                bool search = agent.opponent >= 0 && near && climb.wait < 2.4f && (!known || here == known);
                Point spot = search ? t.shaft + t.stops[here].lookout : t.entry(here);
                if (map.goal != map.nearest(spot)) map.route(spot);
                // On the narrow top deck, let Mount align along the lip
                // instead of running diagonally toward the open shaft.
                Point gap = spot - pos;
                bool align = here == 3 && !search && fabsf(gap.y) < .16f &&
                             fabsf(gap.x) < .48f && map.walkable(pos, spot);
                if (!align && !map.arrived(pos)) {
                    float yaw = turn(bot, map.steer(pos) - pos);
                    input.lookRight = clampTurn(yaw, dt * Brain::turnSpeed);
                    input.lookUp = clampTurn(bot.m_pitch, dt * 2.5f);
                    if (fabsf(yaw) < .42f) input.held |= NATIVE_ACTION_FORWARD;
                    return true;
                }
                if (search) {
                    input.lookRight = dt * Brain::turnSpeed;
                    input.lookUp = clampTurn(bot.m_pitch, dt * 2.5f);
                    return true;
                }
                int next = near && here < t.levels ? here + 1 : 0;
                climb.begin(known && known != here ? known : next);
            }
        }
    }
    auto c = climb.step(t, pos, z, dt, bot.m_climbing, bot.m_onGround);
    float yaw = turn(bot, c.face);
    input.lookRight = clampTurn(yaw, dt * Brain::turnSpeed);
    input.lookUp = clampTurn(bot.m_pitch + c.pitch, dt * 2.5f);
    if (fabsf(yaw) < .05f) {
        if (c.forward) input.held |= c.forward > 0 ? NATIVE_ACTION_FORWARD : NATIVE_ACTION_BACK;
        if (c.strafe) input.held |= c.strafe > 0 ? NATIVE_ACTION_RIGHT : NATIVE_ACTION_LEFT;
    }
    if (climb.phase == Climb::Walking) {
        streets->route(brain.target);
        brain.checkIn = brain.escape = 0;
    }
    return true;
}
// Once a bot mounts, finish the crossing before reacting to another
// contact. The game can also attach a player during a combat sidestep.
static bool navigateLadder(Agent& agent, CPlayerObject& bot, NativeInput& input,
                           Point pos, float z, float dt, bool walking) {
    auto& route = *agent.route;
    auto& ride = agent.ride;
    auto& brain = agent.brain;
    if (ride.phase == Ride::Idle) {
        int ladder = -1, to = 0;
        if (bot.m_climbing) {
            for (int i = 0; i < arena->ladderCount; ++i) {
                auto& l = arena->ladders[i];
                if (!l.near(pos, z)) continue;
                ladder = i;
                // Step back onto the nearer floor on an accidental mount.
                to = z > (l.low + l.high) * .5f;
                break;
            }
        } else if (walking && bot.m_onGround && route.crossing(route.here)) {
            ladder = arena->shaft[route.here] - 1;
            const auto& l = arena->ladders[ladder];
            to = route.here == l.node[0];
            for (int i = 0; i < g_NumPlayers; ++i) {
                auto* other = g_scene.GetPlayer(i);
                if (!other || other == &bot || other->m_dead) continue;
                const auto* p = other->m_tm.m[3];
                const auto& active = agents[i].ride;
                if ((active.phase != Ride::Idle && active.ladder == ladder) ||
                    (other->m_climbing && l.near({p[0], p[1]}, p[2]))) {
                    route.blocked[ladder] = brain.clock + 5;
                    route.route(brain.target);
                    return true;
                }
            }
        }
        if (ladder < 0) return false;
        ride.start(ladder, to, z);
        if (bot.m_climbing) ride.phase = Ride::Travel;
        brain.cover.finish();
        brain.loseSight();
        brain.stepLeft = brain.escape = brain.checkIn = agent.scanning = 0;
    }
    const auto& l = arena->ladders[ride.ladder];
    float yaw = turn(bot, ride.face(l));
    input.lookRight = clampTurn(yaw, dt * 4);
    input.lookUp = clampTurn(bot.m_pitch + (ride.to ? .48f : -.48f), dt * 3);
    auto c = ride.step(l, pos, z, dt, fabsf(yaw) < .045f, bot.m_climbing, bot.m_onGround);
    if (c.forward) input.held |= c.forward > 0 ? NATIVE_ACTION_FORWARD : NATIVE_ACTION_BACK;
    if (c.strafe) input.held |= c.strafe > 0 ? NATIVE_ACTION_RIGHT : NATIVE_ACTION_LEFT;
    if (c.jump) input.held |= NATIVE_ACTION_JUMP;
    if (ride.phase == Ride::Idle) {
        route.blocked[ride.ladder] = brain.clock + (ride.failed ? 10 : 3);
        route.resetGoal();
        brain.retries = 0;
        brain.searching = brain.sampleIn = brain.memory = 0;
    }
    return true;
}

template<class Map>
static void drive(Map* streets, int port, float frames, NativeInput& input,
                  CPlayerObject* bot, const IVolume* world) {
    auto& agent = agents[port];
    auto* tower = agent.tower;
    const auto* b = bot->m_tm.m[3];
    Point pos{b[0], b[1]};
    auto& brain = agent.brain;
    auto& climb = agent.climb;
    if (bot->m_dead || bot->m_deathTime > 0) {
        Decisions decisions = brain.decisions;
        brain = {};
        brain.decisions = decisions;
        climb = {};
        agent.ride = {};
        if (agent.route) {
            agent.route->resetGoal();
            agent.route->avoidUntil = 0;
            for (auto& until : agent.route->blocked) until = 0;
        }
        agent.opponent = -1;
        agent.scanning = 0;
        for (auto& until : agent.skipUntil) until = 0;
        streets->goal = 0;
        return;
    }
    const float dt = fminf(frames, 4.f) / 59.94f;
    brain.skill = difficulty(EnhancedBotSkill(port));
    brain.clock += dt;
    if (agent.route) {
        agent.route->clock = brain.clock;
        if (navigateLadder(agent, *bot, input, pos, b[2], dt, false)) return;
    }
    CVector3 eye;
    bot->m_camera.GetPosition(eye);
    auto& cover = brain.cover;
    const bool radarEnabled = g_Shell.m_players[port].m_radar;
    Opponents options{agent.opponent};
    // Rotate the tie break with the shooter. Slot zero has no preference.
    for (int offset = 1; offset < g_NumPlayers; ++offset) {
        int other = (port + offset) % g_NumPlayers;
        auto* player = g_scene.GetPlayer(other);
        if (!player || player->m_dead || player->m_deathTime > 0) continue;
        const auto* p = player->m_tm.m[3];
        Point delta{p[0] - pos.x, p[1] - pos.y};
        float bearing = turn(*bot, delta);
        CVector3 torso(p[0], p[1], p[2] + player->m_eyeHeight * .62f);
        bool seen = fabsf(bearing) < 1.12f && clear(*world, CVolFiber(eye, torso), 3);
        if (seen || agent.skipUntil[other] <= brain.clock)
            options.consider(other, delta.length(), bearing, seen, radarEnabled && brain.sampleIn <= dt);
    }
    agent.retarget(options.pick(brain.memory > dt || cover.phase != Cover::Exposed));
    bool alive = agent.opponent >= 0;
    bool visible = options.sight >= 0;
    bool radarOn = alive && radarEnabled;
    auto* opponent = alive ? g_scene.GetPlayer(agent.opponent) : bot;
    const auto* h = opponent->m_tm.m[3];
    Point target{h[0], h[1]};
    float range = fmaxf(.1f, (target - pos).length());
    CVector3 chest(h[0], h[1], h[2] + opponent->m_eyeHeight * .62f);
    if (!alive || bot->m_climbing) cover.finish();
    if (visible && agent.route) {
        agent.route->seenZ = h[2] - .4f;
        agent.route->seenUntil = brain.clock + 2.5f;
        agent.route->searchUntil = 0;
    }
    if (cover.phase == Cover::Exposed || visible)
        brain.seek(*streets, pos, starts, numStarts, dt, visible, radarOn, target);
    if (agent.route && !visible && !brain.throwFrames && cover.phase == Cover::Exposed &&
        navigateLadder(agent, *bot, input, pos, b[2], dt, true)) return;
    if (cover.phase == Cover::Exposed && tower && tower->levels &&
        navigateTower(agent, *bot, input, pos, b[2], dt, visible, h[2])) {
        brain.loseSight();
        brain.stepLeft = 0;
        return;
    }
    auto* w = bot->GetCurrentWeapon();
    brain.preferredRange = idealRange(w ? w->m_weaponType : -1);
    float refire = w && w->m_pProperties ? fmaxf(0, w->m_pProperties->m_refireRate) : 0;
    bool reloading = w && (w->m_bReloading || w->m_clipAmmo == 0);
    const int clip = w && w->m_pProperties ? w->m_pProperties->m_clipSize : 0;
    bool grenade = w && (w->m_weaponType == 33 || w->m_weaponType == 34);
    bool rocket = w && (w->m_weaponType == 30 || w->m_weaponType == 32);
    bool lowAmmo = w && clip > 1 && w->m_reserveAmmo > 0 && w->m_clipAmmo * 10 <= clip * 3;
    if (!grenade) brain.throwFrames = 0;
    if (!climb.level && !brain.throwFrames) {
        CVector3 threat(h[0], h[1], h[2] + opponent->m_eyeHeight);
        useCover(*streets, brain, *world, *bot, pos, threat, dt, visible, reloading, lowAmmo);
    }
    bool sheltered = cover.phase != Cover::Exposed;
    bool close = streets->arrived(pos);
    if (agent.route && agent.route->stalled(pos, !close && !visible && !sheltered && streets->goal)) {
        auto& route = *agent.route;
        route.route(brain.target, route.next[route.here]);
        ++brain.retries;
        brain.escape = .28f;
    }
    // Count time spent circling the same contact, even as seek() tries
    // nearby approaches on this floor.
    bool nearby = brain.tracking && (brain.target - pos).length() < 5.f;
    if (agent.route && !visible && alive && !sheltered &&
        ((agent.route->searchUntil <= brain.clock && (close || nearby)) || brain.retries >= 3)) {
        agent.scanning += dt;
        if (agent.scanning > 3.5f) {
            // An unreachable radar dot may be above or below this floor.
            // Check another contact or patrol. Sight always overrides this.
            agent.skipUntil[agent.opponent] = brain.clock + 6;
            brain.retries = 0;
            brain.sampleIn = 0;
        }
    } else agent.scanning = 0;
    // Scan at a radar destination. The real opponent may be behind us,
    // just outside the cell or on the other side of a wall.
    float yaw;
    float up = bot->m_pitch;
    if (visible || brain.throwFrames > 0) {
        if (visible) {
            // Only the straight projectiles travel at this speed. Keep
            // Frontline's separate arc and hold logic for thrown weapons.
            float speed = w && w->m_pProperties && w->m_pProperties->m_isProjectile ?
                          w->GetBulletSpeed() * w->m_speedScale : 0;
            brain.observe(dt, pos, target, chest.z, speed);
        }
        Point aim = brain.aim - pos;
        yaw = turn(*bot, aim);
        up += atan2f(brain.aimZ - eye.z, fmaxf(.1f, aim.length()));
        if (grenade) up += fminf(.22f, fmaxf(0, (aim.length() - 11) * .022f));
    } else if (sheltered) {
        yaw = turn(*bot, brain.aim - pos);
    } else {
        yaw = close ? 1.5f * dt : turn(*bot, streets->steer(pos) - pos);
    }
    input.lookRight = clampTurn(yaw, dt * Brain::turnSpeed);
    input.lookUp = clampTurn(up, dt * 2.5f);
    bool shoot = brain.fire(dt, visible, yaw, up, range, refire);

    brain.reloadIn -= dt;
    if (grenade && brain.throwGrenade(dt, bot->m_grenadeHoldTime, range,
                                     shoot && !reloading && !sheltered)) {
        input.held |= NATIVE_ACTION_FIRE;
        return;
    }
    if (w && !w->m_bReloading) {
        bool topUp = !visible && w->m_reserveAmmo > 0 && (w->m_clipAmmo * 2 < clip ||
                     (cover.phase == Cover::Hold && w->m_clipAmmo * 4 < clip * 3));
        if (w->m_clipAmmo == 0 || topUp) {
            if (brain.reloadIn <= 0) {
                input.held |= w->m_reserveAmmo ? NATIVE_ACTION_RELOAD : NATIVE_ACTION_NEXT_WEAPON;
                brain.reloadIn = 1;
            }
        } else if (shoot && !grenade && (!rocket || range >= 5)) input.held |= NATIVE_ACTION_FIRE;
    }

    if (sheltered) {
        brain.checkIn = brain.escape = brain.stepLeft = 0;
        if (cover.phase == Cover::Hold) return;
        Point goal = cover.phase == Cover::Retreat ? cover.hide : cover.edge;
        float angle = turn(*bot, goal - pos);
        if (cosf(angle) > .4f) input.held |= NATIVE_ACTION_FORWARD;
        if (cosf(angle) < -.4f) input.held |= NATIVE_ACTION_BACK;
        if (sinf(angle) > .4f) input.held |= NATIVE_ACTION_RIGHT;
        if (sinf(angle) < -.4f) input.held |= NATIVE_ACTION_LEFT;
        return;
    }
    float turnLimit = agent.route && agent.route->doorway ? .12f : .7f;
    bool moving = !visible && !close && fabsf(yaw) < turnLimit;
    int escape = brain.recover(*streets, pos, dt, moving);
    auto* f = bot->m_tm.m[1];
    if ((rocket || grenade) && visible && !climb.level && range < 6 && fabsf(yaw) < .5f &&
        streets->walkable(pos, pos - Point{f[0], f[1]} * 1.1f)) {
        input.held |= NATIVE_ACTION_BACK;
        return;
    }
    bool advance = !climb.level && visible && !reloading && bot->m_onGround &&
        brain.approach(*streets, pos, {f[0], f[1]}, range, yaw);
    int side = brain.sidestep(dt, !climb.level && visible && !advance, yaw, reloading, [&](int sign, float distance) {
        auto* r = bot->m_tm.m[0];
        Point end = pos + Point{r[0], r[1]} * (sign * distance);
        if (!bot->m_onGround || !streets->walkable(pos, end)) return false;
        CVector3 peek(end.x, end.y, eye.z);
        return reloading || clear(*world, CVolFiber(peek, chest), 3);
    });
    if (side) {
        input.held |= side > 0 ? NATIVE_ACTION_RIGHT : NATIVE_ACTION_LEFT;
    } else if (!visible && escape) {
        input.held |= NATIVE_ACTION_BACK | (escape > 0 ? NATIVE_ACTION_RIGHT : NATIVE_ACTION_LEFT);
        input.lookRight = 0;
    } else if (moving || advance) input.held |= NATIVE_ACTION_FORWARD;
}

} // namespace duel

void EnhancedBotInput(int port, float frames, NativeInput& input) {
    using namespace duel;
    if (g_bMPEndLevel || frames <= 0) return;
    auto* bot = g_scene.GetPlayer(port);
    if (!bot || !g_scene.m_world) return;
    auto* world = g_scene.m_world->GetWorldBoundingVolume((ISceneNode::EVolumeType)0);
    if (!world) return;
    const auto* b = bot->m_tm.m[3];
    Point pos{b[0], b[1]};
    auto& agent = agents[port];

    if (!ready) {
        if (port != 1) return;
        auto& streets = agent.streets;
        auto& tower = agent.tower;
        auto sample = [&](Point p, float prior, float& z) {
            return ground(*world, p, prior, z);
        };
        if (!streets && !arena) {
            if (!bot->m_onGround) return;
            begin(agent, pos, b[2]);
            if (arena) {
                for (int i = 0; i < numStarts; ++i) arena->seed(starts[i], startZ[i], sample);
                arena->seed(pos, b[2], sample);
                int ordinal = 0;
                for (int i = 0; i < g_pNumTriggers; ++i) {
                    auto* d = g_pTriggerObjects[i].m_data;
                    if (!d || d->m_type != 5 || d->field_0x48 != 0x2070A66D) continue;
                    // Shape ID and three 12.4 dimensions from proxtrig.cpp.
                    int16_t shape[4];
                    std::memcpy(shape, d->unk_0x2C, sizeof(shape));
                    auto* p = d->m_position;
                    Ladder ladder{};
                    if (ladder.setup(g_Shell.m_mpStage, ++ordinal, {p[0],p[1]}, p[2], shape, sample))
                        arena->addLadder(ladder, sample);
                }
            }
        }
        if (arena) {
            if (!arena->scan(300, sample)) return;
            arena->findPassages([&](Point a, float z, Point b, float floor) {
                for (int k = 1; k < 6; ++k) {
                    float height;
                    if (!sample(a + (b - a) * (k / 6.f), z, height)) return false;
                }
                CVolCapsule body;
                body.m_radius = .41f;
                for (float h : {.6f, 1.f, 1.49f}) {
                    body.m_line.SetSE(CVector3(a.x, a.y, z + h), CVector3(b.x, b.y, floor + h));
                    if (!clear(*world, body, 1)) return false;
                }
                return true;
            });
            arena->findExits([&](Point a, float z, Point b, float floor) {
                return clearDrop(*world, a, z, b, floor);
            });
            for (int i = 1; i < g_NumPlayers; ++i) agents[i].route = new ArenaRoute(*arena);
            ready = true;
        } else {
            if (!streets->scan(160, sample)) return;
            if (tower && !tower->levels) {
                tower->start(tower->shaft, *streets, sample);
                if (tower->levels) starts[numStarts++] = tower->entry(0);
            }
            ready = !tower || tower->scan(sample);
            if (!ready) return;
            // Scan the level once. Each bot owns the mutable route tables,
            // including those of the ladder landings.
            for (int i = 2; i < g_NumPlayers; ++i) {
                agents[i].streets = new Streets(*streets);
                if (tower) agents[i].tower = new Tower(*tower);
            }
        }
    }
    if (arena) {
        if (!arena->count) return;
        if (agent.ride.phase == Ride::Idle) agent.route->locate(pos, b[2] - .4f);
        drive(agent.route, port, frames, input, bot, world);
    } else if (agent.streets->count) {
        drive(agent.streets, port, frames, input, bot, world);
    }
}

void EnhancedReleaseBot() {
    for (auto& agent : duel::agents) {
        delete agent.route;
        delete agent.tower;
        delete agent.streets;
        agent = {};
    }
    delete duel::arena;
    duel::arena = nullptr;
    duel::numStarts = 0;
    duel::ready = false;
}
