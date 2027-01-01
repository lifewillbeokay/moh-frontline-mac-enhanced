// Native save slot. All files are authenticated before parsing.
extern "C" uintptr_t FEStateHostBase();
extern "C" uintptr_t FEStateHostSize();
extern "C" int FEStateTransfer(int, bool);
extern "C" size_t FEStateRecords(const uintptr_t**);
extern "C" size_t FEStateExtras(const uintptr_t**);
extern "C" uintptr_t FEStateTag(uintptr_t);
extern "C" void FEStatePointer(void*, const void*);
extern "C" void FEStateBodyFile(int, bool);
extern "C" void FEStateTakeBodies();
extern "C" uint32_t FEStateAddr(const void* p) { return p ? NativePtrToAddr(p) : 0; }
extern "C" void* FEStatePtr(uint32_t a) { return a ? NativeAddrToPtr(a) : nullptr; }
extern "C" void FEStateResetExtras();
extern "C" void FEStateFreeze();
extern "C" void FEStateClearBodies();
#include "StateFiles.hpp"
namespace disk {
struct Header {
    uint64_t magic = 0x50523336320003, tick, count, bytes, addr[3], size[3], helpers, pair[6], tail, segments,
             fields, stage;
};
struct Field {
    uint32_t at, kind, delta;
};
static_assert(sizeof(Header) == 21 * 8);
static void check(bool ok, int line) {
    if (!ok) {
        fprintf(stderr, "[disk] rejected at %d\n", line);
        throw int(Broken);
    }
}
#define NEED(test) disk::check((test), __LINE__)
static Header describe(int tick, const Waiters& w, size_t bytes) {
    NEED(w.count == 3);
    Header h{};
    h.tick = tick;
    h.stage = current.load();
    h.count = (StateStackLimit() - g_arenaLo) / kPage;
    h.bytes = bytes;
    h.addr[0] = g_nativeArenaBase;
    h.size[0] = NATIVE_WINDOW_SIZE;
    h.addr[1] = g_nativeImageBase;
    h.size[1] = g_nativeImageSize;
    h.addr[2] = FEStateHostBase();
    h.size[2] = FEStateHostSize();
    h.helpers = w.count;
    for (int i = 0; i < w.count; i++) {
        h.pair[2 * i] = NativePtrToAddr(w.threads[i]);
        h.pair[2 * i + 1] = NativePtrToAddr(w.queues[i]);
    }
    for (int i = 0; i < g_numSegments; i++)
        h.segments += states::align(g_segments[i].size);
    h.tail = h.segments + states::align(StateHeaps().bytes) + states::align(StateClock().bytes) +
             states::align(StateSound().bytes);
    return h;
}
static size_t position(const Header& h, const states::Snapshot& s, uintptr_t p) {
    uintptr_t d = p - (uintptr_t)g_arenaLo;
    if (d < h.count * kPage) {
        const auto page = s.page[d / kPage];
        if (page) return (page - 1ull) * kPage + d % kPage;
        return SIZE_MAX;
    }
    if (p - h.addr[1] < h.size[1]) {
        size_t off = h.bytes - h.tail;
        for (int i = 0; i < g_numSegments; i++) {
            auto& seg = g_segments[i];
            if (p - (uintptr_t)seg.addr < seg.size) return off + p - (uintptr_t)seg.addr;
            off += states::align(seg.size);
        }
    }
    return SIZE_MAX;
}
// Imports are dyld-owned and must always point to this process.
static void imports(const Header& h, states::Snapshot& s, bool load) {
    auto* mh = (const mach_header_64*)g_nativeImageBase;
    auto* cmd = (const load_command*)(mh + 1);
    for (uint32_t i = 0; i < mh->ncmds; i++) {
        if (cmd->cmd == LC_SEGMENT_64) {
            auto* seg = (const segment_command_64*)cmd;
            auto* sec = (const section_64*)(seg + 1);
            for (uint32_t j = 0; j < seg->nsects; j++, sec++) {
                auto type = sec->flags & SECTION_TYPE;
                if (type != S_LAZY_SYMBOL_POINTERS && type != S_NON_LAZY_SYMBOL_POINTERS) continue;
                auto* live = (uint8_t*)(g_nativeImageBase + sec->addr);
                auto at = position(h, s, (uintptr_t)live);
                if (at == SIZE_MAX) continue;
                NEED(at + sec->size <= s.bytes);
                if (load)
                    memcpy(s.data + at, live, sec->size);
                else
                    memset(s.data + at, 0, sec->size);
            }
        }
        cmd = (const load_command*)((const char*)cmd + cmd->cmdsize);
    }
}
static void io(int fd, void* p, size_t n, bool load) {
    auto* b = (char*)p;
    while (n) {
        ssize_t k = load ? read(fd, b, n) : write(fd, b, n);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) throw load ? int(Broken) : failure();
        b += k;
        n -= k;
    }
}

constexpr size_t limit = 500000;
// A single outstanding immutable snapshot, shared by all six destinations.
struct Frozen {
    uint8_t *view, *tail;
    size_t length;
    Waiters helpers;
    Header h;
    Seal info;
    void* bankDest;
    mach_vm_address_t bankView;
    size_t bankLength;
};
static Frozen job{};
// Sound banks are the single largest contiguous section outside the arena.
// Adopt the same snapshot method when the existing allocation is page-aligned.
extern "C" void FEStateFreezeBank(void* dst, void* src, size_t length) {
    vm_prot_t cur = 0, max = 0;
    mach_vm_address_t copy = 0;
    if (job.view && (uintptr_t(src) % vm_page_size) == 0 && (length % vm_page_size) == 0 &&
        mach_vm_remap(mach_task_self(), &copy, length, 0, VM_FLAGS_ANYWHERE, mach_task_self(),
                      (mach_vm_address_t)src, TRUE, &cur, &max, VM_INHERIT_NONE) == KERN_SUCCESS) {
        job.bankView = copy;
        job.bankDest = dst;
        job.bankLength = length;
    } else
        memcpy(dst, src, length);
}
static void prepare() {
    if (job.tail || dir < 0) return;
    constexpr size_t size = 32u << 20;
    job.tail = (uint8_t*)calloc(1, size);
    if (!job.tail) return;
    for (size_t i = 0; i < size; i += kPage)
        ((volatile uint8_t*)job.tail)[i] = 0;
}
static int capture(int slot, const Waiters& helpers) {
    auto& j = job;
    if (!j.tail || j.view) throw int(Resource);
    j.info = seal(slot);
    j.helpers = helpers;
    j.h = describe(++ident, helpers, 0);
    j.length = j.h.count * kPage;
    NEED(j.h.tail <= (32u << 20) && FEStateBodies(0, false));
    FEStateTakeBodies();
    struct Locked {
        Locked() { Lock(); }
        ~Locked() { Unlock(); }
    };
    {
        Locked hold;
        FEStateResetExtras();
        // The snapshot and the live game initially share anonymous pages. The OS
        // makes private copies on mutation. Both mappings belong to this process.
        mach_vm_address_t copy = 0;
        vm_prot_t cur = 0, max = 0;
        auto status = mach_vm_remap(mach_task_self(), &copy, j.length, 0, VM_FLAGS_ANYWHERE, mach_task_self(),
                                    (mach_vm_address_t)g_arenaLo, TRUE, &cur, &max, VM_INHERIT_NONE);
        NEED(status == KERN_SUCCESS && (cur & VM_PROT_READ));
        j.view = (uint8_t*)copy;
        uint8_t* cursor = j.tail;
        for (int i = 0; i < g_numSegments; i++) {
            auto& seg = g_segments[i];
            memcpy(cursor, seg.addr, seg.size);
            cursor += states::align(seg.size);
        }
        for (auto part : {StateHeaps(), StateSound(), StateClock()}) {
            part.save(cursor);
            cursor += states::align(part.bytes);
        }
        NEED(cursor == j.tail + j.h.tail);
        FEStateFreeze();
    }
    return 1;
}
static void pack(int tick) {
    auto& j = job;
    auto h = j.h;
    NEED((int)h.tick == tick);
    states::Snapshot s{};
    struct Reclaim {
        states::Snapshot& s;
        ~Reclaim() { states::release(s); }
    } reclaim{s};
    s.waiters = j.helpers;
    s.page = (uint32_t*)calloc(h.count, sizeof(uint32_t));
    NEED(s.page);
    // Scan the immutable view off-thread. Never consult the mutating live
    // arena to decide whether a page belongs in this save.
    size_t n = 0;
    for (size_t i = 0; i < h.count; ++i)
        if (!AllZero(j.view + kPage * i)) s.page[i] = ++n;
    h.bytes = s.bytes = kPage * n + h.tail;
    s.data = (uint8_t*)malloc(h.bytes);
    NEED(s.data);
    for (size_t i = 0; i < h.count; ++i)
        if (auto page = s.page[i]) memcpy(s.data + kPage * (page - 1), j.view + kPage * i, kPage);
    NEED(mach_vm_deallocate(mach_task_self(), (mach_vm_address_t)j.view, j.length) == KERN_SUCCESS);
    j.view = nullptr;
    if (j.bankView) memcpy(j.bankDest, (void*)j.bankView, j.bankLength);
    memcpy(s.data + kPage * n, j.tail, h.tail);
    std::unique_ptr<Field[]> fields(new Field[limit]);
    auto* rec = fields.get();
    NEED(rec && s.data);
    for (int i = 0; i < s.waiters.count; ++i) {
        auto off = position(h, s, (uintptr_t)&s.waiters.threads[i]->context);
        NEED(off < s.bytes - sizeof(OSContext));
        memset(s.data + off, 0, sizeof(OSContext));
    }
    const uintptr_t* loc = nullptr;
    imports(h, s, false);
    auto count = FEStateRecords(&loc);
    auto add = [&](size_t off, uintptr_t tag, bool explicitPart) {
        if (off >= h.bytes - 7) return;
        uintptr_t v;
        memcpy(&v, s.data + off, 8);
        if (!v || (!explicitPart && v != tag)) return;
        for (uint32_t k = 0; k < 3; ++k) {
            if (v - h.addr[k] >= h.size[k]) continue;
            NEED(h.fields < limit);
            rec[h.fields++] = {(uint32_t)off, k, uint32_t(v - h.addr[k])};
            return;
        }
    };
    for (size_t i = 0; i < count; i++) {
        auto p = loc[i];
        size_t off = position(h, s, p);
        if (off != SIZE_MAX) add(off, FEStateTag(i), false);
    }
    auto extras = FEStateExtras(&loc);
    // The pinned heap and audio layouts produce a fixed number of external fields.
    NEED(extras == 406);
    for (size_t i = 0; i < extras; i++)
        add(kPage * n + loc[i] - (uintptr_t)j.tail, 0, true);
    auto* pages = s.page;
    auto* data = s.data;
    Temp temp(j.info.index);
    const int fd = temp.fd;
    io(fd, &j.info, sizeof(j.info), false);
    {
        auto file = h;
        std::sort(rec, rec + h.fields, [](const Field& a, const Field& b) { return a.at < b.at; });
        uint32_t end = 0;
        for (size_t i = 0; i < h.fields; i++) {
            NEED(rec[i].at >= end);
            end = rec[i].at + 8;
            // Clear only the actual pointer field. Load reconstructs the address.
            memset(data + rec[i].at, 0, 8);
        }
        io(fd, &file, sizeof file, false);
        io(fd, pages, h.count * 4, false);
        io(fd, rec, h.fields * sizeof(Field), false);
        io(fd, data, h.bytes, false);
        FEStateBodyFile(fd, false);
        // Commit on the utility worker while gameplay continues. Only a fully
        // written, sealed file can replace the last good slot in this directory.
        temp.commit(j.info.index);
        remember(j.info.index, j.info, 0);
    }
}
static void recycle() {
    if (job.bankView) mach_vm_deallocate(mach_task_self(), job.bankView, job.bankLength);
    job.bankView = 0;
    if (job.view) mach_vm_deallocate(mach_task_self(), (mach_vm_address_t)job.view, job.length);
    job.view = nullptr;
    FEStateClearBodies();
}
static int restore(int slot, const Waiters& w) {
    char filename[32];
    name(filename, slot);
    FD input(openat(dir, filename, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK));
    int fd = input.fd;
    if (fd < 0) throw int(errno == ENOENT ? Empty : IO);
    Seal file{};
    try {
        authenticate(slot, fd, file);
    } catch (int code) {
        remember(slot, file, code);
        throw;
    }
    if (file.stage != current) throw int(WrongStage);
    Header h;
    io(fd, &h, sizeof h, true);
    NEED(h.stage == file.stage && h.magic == Header{}.magic && h.tick > 0 && h.tick <= INT_MAX &&
         h.helpers == 3 && h.bytes < 128 * 1024 * 1024 && h.count == (StateStackLimit() - g_arenaLo) / kPage);
    if (w.count != 3) throw int(Layout);
    auto fresh = describe(h.tick, w, h.bytes);
    NEED(h.segments == fresh.segments && h.tail == fresh.tail && !memcmp(h.size, fresh.size, sizeof h.size));
    if (memcmp(h.pair, fresh.pair, sizeof h.pair)) throw int(Layout);
    fprintf(stderr, "[disk] moved arena=%d game=%d host=%d matched=%d\n", h.addr[0] != fresh.addr[0],
            h.addr[1] != fresh.addr[1], h.addr[2] != fresh.addr[2], w.count);

    states::Snapshot s{};
    struct Reclaim {
        states::Snapshot& s;
        ~Reclaim() { states::release(s); }
    } reclaim{s};
    s.waiters = w;
    s.stamp = 1;
    s.bytes = h.bytes;
    s.page = (uint32_t*)malloc(h.count * 4);
    s.data = (uint8_t*)malloc(h.bytes);
    NEED(s.page && s.data && h.fields > 1000 && h.fields <= limit);
    io(fd, s.page, h.count * 4, true);
    size_t packed = 0;
    for (size_t i = 0; i < h.count; i++)
        if (s.page[i]) NEED(s.page[i] == ++packed);
    NEED(packed * kPage + h.tail == h.bytes);
    std::unique_ptr<Field[]> fields(new Field[h.fields]);
    auto* rec = fields.get();
    NEED(rec);
    io(fd, rec, h.fields * sizeof(Field), true);
    io(fd, s.data, h.bytes, true);
    FEStateBodyFile(fd, true);
    char extra;
    NEED(read(fd, &extra, 1) == 0);
    // Re-seed the tracking metadata for future snapshots in this process.
    // An offset in packed storage must be translated back to its live field.
    std::unique_ptr<uint8_t*[]> buffers(new uint8_t*[packed + 1]());
    auto** bases = buffers.get();
    NEED(bases);
    for (size_t i = 0; i < h.count; i++)
        if (auto page = s.page[i]) bases[page - 1] = g_arenaLo + i * kPage;
    size_t end = 0;
    for (size_t i = 0; i < h.fields; i++) {
        auto [at, k, delta] = rec[i];
        NEED(k < 3 && at >= end && at + 8ull <= h.bytes && delta < h.size[k]);
        uintptr_t value;
        memcpy(&value, s.data + at, 8);
        NEED(!value);
        value = fresh.addr[k] + delta;
        memcpy(s.data + at, &value, 8);
        end = at + 8;
        uint8_t* dst = nullptr;
        if (at < packed * kPage) {
            dst = bases[at / kPage] + at % kPage;
        } else if (at < packed * kPage + h.segments) {
            size_t off = at - packed * kPage;
            for (int j = 0; j < g_numSegments; j++) {
                auto& seg = g_segments[j];
                if (off < seg.size) {
                    NEED(off + 8 <= seg.size);
                    dst = (uint8_t*)seg.addr + off;
                    break;
                }
                NEED(off >= states::align(seg.size));
                off -= states::align(seg.size);
            }
            NEED(dst);
        }
        if (dst) FEStatePointer(dst, (void*)value);
    }

    imports(fresh, s, true);
    states::slots[0] = s;
    int applied = states::transfer(0, true, w);
    states::slots[0] = {};
    if (applied != 1) throw int(Layout);
    return 1;
}
static int transfer(int i, bool load, const Waiters& w) {
    if (dir < 0) return IO;
    if (writing.load() != -1 || closing.load()) return Busy;
    if (w.count != 3) return 0;
    // Include the capture itself in the quit barrier, before handing off to GCD.
    if (!load) dispatch_group_enter(group);
    try {
        if (load) return restore(i, w);
        if (closing.load()) throw int(Busy);
        writing = i;
        capture(i, w);
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
          int result = 1;
          try {
              pack(int(job.h.tick));
          } catch (int code) {
              result = code;
          } catch (...) {
              result = Resource;
          }
          recycle();
          fprintf(stderr, "[state-file] completed slot=%d result=%d\n", i, result);
          completion.store(result);
          writing.store(-1);
          dispatch_group_leave(group);
        });
        return 1;
    } catch (int e) {
        if (!load) {
            recycle();
            writing = -1;
            dispatch_group_leave(group);
        }
        return e;
    } catch (...) {
        if (!load) {
            recycle();
            writing = -1;
            dispatch_group_leave(group);
        }
        return Resource;
    }
}
} // namespace disk
#undef NEED
