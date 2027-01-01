// Included in os/reboot.cpp. Reuse the loader's writable segment map, but
// never overwrite its cold boot image. Adapted from chocoguy/FrontlineRewritten
// 07f2da25, platform/src/os/rewind.cpp. Disk restores use the same validated transfer as in-memory loads.
#include <dispatch/dispatch.h>
#include <atomic>
#include <ctime>
#include "../mesh/mesh_cache.h"

namespace frontline::os {
namespace states {
constexpr int slotCount = 6;
struct Snapshot {
    Waiters waiters;
    uint32_t* page; // logical page -> packed index plus one, zero for blank
    uint8_t* data;
    size_t bytes;
    int stamp;
};
Snapshot slots[slotCount]{};
std::atomic<bool> active{false};
std::atomic<int> request{0};

void release(Snapshot& copy) {
    std::free(copy.page);
    std::free(copy.data);
    copy = {};
}

size_t align(size_t n) { return (n + 63) & ~size_t(63); }
void parallel(size_t n, void (^work)(size_t, size_t)) {
    constexpr size_t chunk = 128;
    dispatch_apply((n + chunk - 1) / chunk, dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0),
                   ^(size_t k) {
        size_t end = (k + 1) * chunk;
        work(k * chunk, end < n ? end : n);
    });
}

bool verify(const Snapshot& copy, size_t pages) {
    size_t bad = 0, used = 0;
    for (size_t i = 0; i < pages; ++i) {
        const uint8_t* p = g_arenaLo + i * kPage;
        if (copy.page[i]) {
            bad += std::memcmp(p, copy.data + used, kPage) != 0;
            used += kPage;
        } else bad += !AllZero(p);
    }
    for (int j = 0; j < g_numSegments; ++j) {
        auto& seg = g_segments[j];
        bad += std::memcmp(seg.addr, copy.data + used, seg.size) != 0;
        used += align(seg.size);
    }
    std::fprintf(stderr, "[states] verify differences=%zu\n", bad);
    return bad == 0;
}

// Called exclusively at a level frame boundary on the main game thread.
// All potentially failing allocations precede the destructive part of a load.
int transfer(int index, bool load, const Waiters& waiters) {
    auto& slot = slots[index];
    if (load && (!slot.data || !slot.waiters.matches(waiters))) return -1;
    size_t count = (StateStackLimit() - g_arenaLo) / kPage;
    auto* touched = static_cast<char*>(std::malloc(count));
    if (!touched) return -1;
    if (mincore(g_arenaLo, count * kPage, touched))
        std::memset(touched, MINCORE_INCORE, count);
    constexpr int resident = MINCORE_INCORE | MINCORE_PAGED_OUT;
    Snapshot next{};
    auto& copy = load ? slot : next;
    StatePart parts[] = {StateHeaps(), StateSound(), StateClock()};
    if (!load) {
        copy.waiters = waiters;
        copy.page = static_cast<uint32_t*>(std::calloc(count, sizeof(uint32_t)));
        if (!copy.page) {
            std::free(touched);
            return -1;
        }
        parallel(count, ^(size_t a, size_t b) {
            for (size_t i = a; i < b; ++i)
                touched[i] = (touched[i] & resident) && !AllZero(g_arenaLo + i * kPage);
        });
    }
    size_t pages = 0;
    for (size_t i = 0; i < count; ++i) {
        if (load) pages += copy.page[i] != 0;
        else if (touched[i]) copy.page[i] = ++pages;
    }
    size_t bytes = pages * kPage;
    for (int i = 0; i < g_numSegments; ++i) bytes += align(g_segments[i].size);
    for (auto& part : parts) bytes += align(part.bytes);
    if (!load) {
        copy.bytes = bytes;
        copy.data = static_cast<uint8_t*>(std::malloc(bytes));
    }
    if (!copy.data || !parts[1].bytes || copy.bytes != bytes || !FEStateBodies(index, load)) {
        release(next);
        std::free(touched);
        return -1;
    }
    if (load) {
        ResetGx(); // finish outstanding Metal work before recycling buffers
        mesh::ForgetMeshes();
    }
    Lock();
    OSContext contexts[Waiters::limit];
    if (load)
        for (int i = 0; i < waiters.count; ++i)
            contexts[i] = waiters.threads[i]->context;
    auto* data = copy.data;
    auto* page = copy.page;
    parallel(count, ^(size_t a, size_t b) {
        for (size_t i = a; i < b; ++i) {
            uint8_t* here = g_arenaLo + i * kPage;
            if (page[i]) {
                uint8_t* saved = data + size_t(page[i] - 1) * kPage;
                if (load) std::memcpy(here, saved, kPage);
                else std::memcpy(saved, here, kPage);
            } else if (load && (touched[i] & resident) && !AllZero(here)) {
                std::memset(here, 0, kPage);
            }
        }
    });
    uint8_t* cursor = data + pages * kPage;
    for (int i = 0; i < g_numSegments; ++i) {
        auto& seg = g_segments[i];
        if (load) std::memcpy(seg.addr, cursor, seg.size);
        else std::memcpy(cursor, seg.addr, seg.size);
        cursor += align(seg.size);
    }
    if (load) {
        // Compare before reinstating live pthread contexts. Test builds only.
        if (std::getenv("FE_SMOKE") && std::getenv("FE_STATE_CHECK"))
            verify(copy, count);
        for (int i = 0; i < waiters.count; ++i)
            waiters.threads[i]->context = contexts[i];
    }
    for (auto& part : parts) {
        if (load) part.load(cursor);
        else part.save(cursor);
        cursor += align(part.bytes);
    }
    Unlock();
    std::free(touched);
    if (load) {
        StateWakeClock();
        StateFlushOutput();
        StateClearInput();
    } else {
        std::time_t now = std::time(nullptr);
        std::tm tm{};
        localtime_r(&now, &tm);
        next.stamp = tm.tm_hour * 10000 + tm.tm_min * 100 + tm.tm_sec;
        release(slot);
        slot = next;
    }
    return 1;
}
} // namespace states

#include "StateArchive.hpp"

extern "C" bool FEStatePersistent() { return disk::dir >= 0; }

void StateResetSlots() {
    if (disk::group) dispatch_group_wait(disk::group, DISPATCH_TIME_FOREVER);
    disk::completion = disk::current = disk::requested = 0;
    disk::ready = false;
    states::active.store(false);
    states::request.store(0);
    for (auto& s : states::slots) states::release(s);
    FEStateDropBodies();
}

extern "C" void EnhancedQuick(bool load) {
    int empty = 0;
    if (states::active.load()) states::request.compare_exchange_strong(empty, load ? -1 : 1);
}
extern "C" void FEStateLevel(bool active) {
    if (active) disk::prepare();
    states::active.store(active);
    states::request.store(0);
}
extern "C" int FEStateRequest() { return states::request.exchange(0); }
extern "C" int FEStateStamp(int i) {
    if (FEStatePersistent()) {
        if (FEStateStatus(i) == disk::Empty) return -1;
        time_t when = FEStateDate(i);
        struct tm local{};
        localtime_r(&when, &local);
        return local.tm_hour * 10000 + local.tm_min * 100 + local.tm_sec;
    }
    return i >= 0 && i < states::slotCount && states::slots[i].data ? states::slots[i].stamp : -1;
}
extern "C" int FEStateTransfer(int i, bool load) {
    if (!states::active.load() || i < 0 || i >= states::slotCount || !CanReboot() || !CanLeaveHere())
        return -1;
    SafePoint();
    BOOL previous = OSDisableInterrupts();
    Waiters waiters{};
    int result = 0;
    if (StateDiscIdle() && StateWaiters(waiters)) {
        auto start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        result = FEStatePersistent() ? disk::transfer(i, load, waiters)
                                     : states::transfer(i, load, waiters);
        if (std::getenv("FE_SMOKE")) {
            double ms = (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start) * 1.e-6;
            std::fprintf(stderr, "[states] %s %d result=%d bytes=%zu ms=%.2f\n",
                         load ? "load" : "save", i, result, states::slots[i].bytes, ms);
        }
    }
    OSRestoreInterrupts(previous);
    return result;
}
} // namespace frontline::os
