// Track typed stores and the bits they wrote. Registers one
// candidate per location, even if a later store changes the pointed-to object.
#include <mach-o/getsect.h>
#include <sys/mman.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <atomic>
namespace state_pointers {
constexpr size_t maxSlots = 2u << 20;
struct Region {
    uintptr_t base;
    size_t size;
    uint64_t* tag;
    uint64_t* find(uintptr_t p, size_t n) const {
        if (p - base >= size || n > size - (p - base) || (p & 3)) return nullptr;
        return tag + ((p - base) / 4);
    }
};
Region arena{}, image{};
std::atomic<size_t> nslots{};
uintptr_t* slots;
static uint64_t* find(uintptr_t p, size_t n) {
    auto* s = arena.find(p, n);
    return s ? s : image.find(p, n);
}
static void mark(uintptr_t loc, uint64_t* tag, uint64_t value) {
    if (value <= 0xffffffffu) return;
    if (__atomic_load_n(tag, __ATOMIC_RELAXED) == value) return;
    if (!__atomic_exchange_n(tag, value, __ATOMIC_RELAXED)) {
        auto i = nslots.fetch_add(1, std::memory_order_relaxed);
        if (i >= maxSlots) return;
        slots[i] = loc;
    }
}
static void* space(size_t n) {
    auto* p = mmap(nullptr, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    return p == MAP_FAILED ? nullptr : p;
}
constexpr unsigned maxExtras = 2048;
uintptr_t extras[maxExtras];
size_t count;
bool collecting;

extern "C" void FEStatePointer(void* dst, const void* value) {
    auto p = (uintptr_t)dst;
    if ((uintptr_t)value <= 0xffffffffu) return;
    if (auto t = find(p, 8)) mark(p, t, (uintptr_t)value);
}
extern "C" void FEStateCopy(void* dst, const void* src, size_t n) {
    if (n < 8 || dst == src) return;
    uintptr_t d = (uintptr_t)dst, s = (uintptr_t)src;
    auto* a = find(s, n);
    if (!a) return;
    auto* b = find(d, n);
    if (!b) return;
    size_t len = (n - 8) / 4 + 1;
    for (size_t j = 0; j < len; j++) {
        size_t i = (d > s && d - s < n) ? len - 1 - j : j;
        auto v = __atomic_load_n(a + i, __ATOMIC_RELAXED);
        if (v) mark(d + 4 * i, b + i, v);
    }
}
extern "C" void FEStateInit(uintptr_t a, size_t as, uintptr_t m, size_t ms) {
    if (!m || !ms) return;
    slots = (uintptr_t*)space(maxSlots * sizeof(uintptr_t));
    arena = {a, as, (uint64_t*)space(2 * as)};
    image = {m, ms, (uint64_t*)space(2 * ms)};
    if (!slots || !arena.tag || !image.tag) {
        if (slots) munmap(slots, maxSlots * sizeof(uintptr_t));
        if (arena.tag) munmap(arena.tag, 2 * as);
        if (image.tag) munmap(image.tag, 2 * ms);
        slots = nullptr;
        arena = image = {};
        return;
    }
    unsigned long bytes = 0;
    auto* list = (uintptr_t*)getsectiondata((const mach_header_64*)m, "__DATA_CONST", "__state_ptrs", &bytes);
    for (size_t i = 0; i < bytes / 8; i++) {
        uintptr_t value;
        std::memcpy(&value, (void*)list[i], 8);
        FEStatePointer((void*)list[i], (void*)value);
    }
    fprintf(stderr, "[types] static=%lu\n", bytes / 8);
}
extern "C" void FEStateResetExtras() {
    count = 0;
    collecting = true;
}
extern "C" void FEStateExtra(void* loc) {
    if (!collecting) return;
    if (count >= maxExtras) return; // the archive rejects an unexpected count
    extras[count++] = (uintptr_t)loc;
}
extern "C" size_t FEStateExtras(const uintptr_t** out) {
    *out = extras;
    return count;
}
// Keep the type evidence synchronized with the slot. In particular the audio
// thread can advance stream cursors immediately after the snapshot unlocks.
static uintptr_t frozen[maxSlots];
static size_t nfrozen;
extern "C" void FEStateFreeze() {
    collecting = false;
    nfrozen = nslots.load();
    if (!slots || nfrozen > maxSlots) throw int(-7);
    for (size_t i = 0; i < nfrozen; i++) {
        auto* p = find(slots[i], 8);
        frozen[i] = p ? __atomic_load_n(p, __ATOMIC_RELAXED) : 0;
    }
}
extern "C" size_t FEStateRecords(const uintptr_t** out) {
    *out = slots;
    return nfrozen;
}
extern "C" uintptr_t FEStateTag(uintptr_t number) { return frozen[number]; }
// MSL sorts records byte by byte. Move their metadata at the swap boundary.
extern "C" void FEStateSwap(void* left, void* right, size_t n) {
    if (left == right || n < 8) return;
    uintptr_t x = (uintptr_t)left, y = (uintptr_t)right;
    auto* a = find(x, n);
    auto* b = find(y, n);
    if (!a || !b) return;
    for (size_t i = 0; 4 * i + 8 <= n; ++i) {
        uintptr_t va = a[i], vb = b[i];
        if (vb) mark(x + 4 * i, a + i, vb);
        if (va) mark(y + 4 * i, b + i, va);
    }
}
extern "C" void FEStateMember(void* dst) {
    uintptr_t v;
    std::memcpy(&v, dst, 8);
    FEStatePointer(dst, (void*)v);
}

} // namespace state_pointers
