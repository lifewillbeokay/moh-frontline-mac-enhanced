// Host-only. Trust only the local app's authenticated files in its own directory.
// A save retains exactly one immutable view until the utility queue publishes it.
namespace disk {
enum Status : int {
    Empty = -2,
    Broken = -3,
    Version = -4,
    IO = -5,
    Busy = -6,
    Resource = -7,
    Layout = -8,
    WrongStage = -9,
    Settings = -10,
    NoSpace = -11,
    Unavailable = -12
};
constexpr size_t maxFile = 160ull << 20;
struct Seal {
    uint8_t mac[32], game[16], host[16];
    uint32_t format, index, stage, mode;
    uint64_t time;
};
static_assert(sizeof(Seal) == 88);
static int dir = -1;
static uint8_t key[32];
static uint32_t video;
static std::atomic<int> current{0}, requested{0}, completion{0}, writing{-1}, closing{0};
static std::atomic<uint64_t> stamps[6]{};
static std::atomic<int> levels[6]{}, errors[6]{}, modes[6]{};
static std::atomic<bool> ready{false};
static dispatch_group_t group;
static int ident = 0;
static int failure() { return (errno == ENOSPC || errno == EDQUOT) ? NoSpace : IO; }
struct FD {
    int fd;
    explicit FD(int f) : fd(f) {}
    FD(const FD&) = delete;
    ~FD() {
        if (fd >= 0) close(fd);
    }
};
static void name(char* out, int slot) { snprintf(out, 32, "state-%d.fls", slot); }
static void uuid(uintptr_t base, uint8_t* id) {
    auto* header = (const mach_header_64*)base;
    auto* cmd = (const load_command*)(header + 1);
    for (unsigned k = 0; k < header->ncmds; k++) {
        if (cmd->cmd == LC_UUID) {
            memcpy(id, ((const uuid_command*)cmd)->uuid, 16);
            return;
        }
        cmd = (const load_command*)((const char*)cmd + cmd->cmdsize);
    }
    throw int(Version);
}
static Seal seal(int i) {
    Seal s{};
    uuid(g_nativeImageBase, s.game);
    uuid(FEStateHostBase(), s.host);
    s.format = 0x464c3401;
    s.index = i;
    s.stage = current.load();
    s.mode = video;
    s.time = std::time(nullptr);
    return s;
}
static void remember(int i, const Seal& s, int error) {
    modes[i] = s.mode;
    levels[i] = error ? 0 : int(s.stage);
    stamps[i] = error ? 0 : s.time;
    errors[i] = error;
}
static bool campaign(uint32_t stage) {
    constexpr uint32_t last[] = {0, 4, 3, 3, 3, 4, 2};
    return stage / 10 < 7 && stage % 10 > 0 && stage % 10 <= last[stage / 10];
}
static void authenticate(int i, int fd, Seal& s, bool full = true) {
    struct stat meta{};
    if (fstat(fd, &meta) || !S_ISREG(meta.st_mode) || meta.st_uid != getuid() ||
        meta.st_size < off_t(sizeof(Seal) + 168) || uint64_t(meta.st_size) > maxFile)
        throw int(Broken);
    if (pread(fd, &s, sizeof s, 0) != sizeof s) throw int(Broken);
    auto fresh = seal(i);
    if (s.format != fresh.format || memcmp(s.game, fresh.game, 16) || memcmp(s.host, fresh.host, 16))
        throw int(Version);
    if (s.index != uint32_t(i) || !campaign(s.stage) || !s.time) throw int(Broken);
    if (!full) {
        if (s.mode != video) throw int(Settings);
        return;
    }
    uint8_t mac[32];
    CCHmacContext ctx;
    CCHmacInit(&ctx, kCCHmacAlgSHA256, key, sizeof key);
    uint8_t buf[8192];
    for (off_t off = 32; off < meta.st_size;) {
        auto n = pread(fd, buf, std::min<off_t>(sizeof buf, meta.st_size - off), off);
        if (n <= 0) throw int(Broken);
        CCHmacUpdate(&ctx, buf, n);
        off += n;
    }
    CCHmacFinal(&ctx, mac);
    if (timingsafe_bcmp(mac, s.mac, 32)) throw int(Broken);
    if (s.mode != video) throw int(Settings);
    if (lseek(fd, sizeof(Seal), SEEK_SET) < 0) throw int(IO);
}
static int inspect(int i, bool full = false) {
    if (i < 0 || i >= 6 || dir < 0) return IO;
    char path[32];
    name(path, i);
    FD input(openat(dir, path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK));
    int code = 0;
    Seal s{};
    if (input.fd < 0)
        code = errno == ENOENT ? Empty : IO;
    else
        try {
            authenticate(i, input.fd, s, full);
        } catch (int e) {
            code = e;
        } catch (...) {
            code = IO;
        }
    remember(i, s, code);
    return code;
}
struct Temp {
    char path[64]{};
    int fd = -1;
    Temp(int i) {
        snprintf(path, sizeof path, ".writing-%d-%08x", i, arc4random());
        fd = openat(dir, path, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
        if (fd < 0) throw failure();
    }
    ~Temp() {
        if (fd >= 0) close(fd);
        if (*path) unlinkat(dir, path, 0);
    }
    void commit(int i) {
        auto len = lseek(fd, 0, SEEK_CUR);
        if (len <= (off_t)sizeof(Seal) || uint64_t(len) > maxFile) throw int(Resource);
        auto* view = (uint8_t*)mmap(nullptr, len, PROT_READ, MAP_PRIVATE, fd, 0);
        if (view == MAP_FAILED) throw failure();
        uint8_t mac[32];
        CCHmac(kCCHmacAlgSHA256, key, sizeof key, view + 32, len - 32, mac);
        munmap(view, len);
        if (pwrite(fd, mac, 32, 0) != 32 || fsync(fd)) throw failure();
        if (close(fd)) {
            fd = -1;
            throw failure();
        }
        fd = -1;
        char final[32];
        name(final, i);
        if (renameat(dir, path, dir, final)) throw failure();
        *path = 0;
        fsync(dir);
    }
};
} // namespace disk
extern "C" bool FEStateConfigure(const char* path, int profile) {
    using namespace disk;
    video = profile;
    group = dispatch_group_create();
    if (!path) return false;
    dir = open(path, O_DIRECTORY | O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (dir < 0) return false;
    auto fail = []() {
        close(dir);
        dir = -1;
        return false;
    };
    if (flock(dir, LOCK_EX | LOCK_NB)) return fail();
    // Losing the key must never silently create a new family over existing saves.
    bool existing = false;
    for (int i = 0; i < 6; i++) {
        char path[32];
        name(path, i);
        struct stat meta{};
        if (!fstatat(dir, path, &meta, AT_SYMLINK_NOFOLLOW))
            existing = true;
        else if (errno != ENOENT)
            return fail();
    }
    FD secret(openat(dir, ".state-key",
                     O_RDWR | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC | (existing ? 0 : O_CREAT), 0600));
    struct stat info{};
    if (secret.fd < 0 || fstat(secret.fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != getuid() ||
        (info.st_mode & 0077))
        return fail();
    if (!info.st_size && !existing) {
        arc4random_buf(key, sizeof key);
        if (write(secret.fd, key, sizeof key) != sizeof key || fsync(secret.fd)) return fail();
    } else if (info.st_size != 32 || read(secret.fd, key, 32) != 32)
        return fail();
    if (auto* stream = fdopendir(dup(dir))) {
        while (auto* e = readdir(stream))
            if (!strncmp(e->d_name, ".writing-", 9)) unlinkat(dir, e->d_name, 0);
        closedir(stream);
    }
    return true;
}
extern "C" void FEStateDrain() {
    disk::closing = 1;
    if (disk::group) dispatch_group_wait(disk::group, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC));
}
extern "C" void FEStateRestartFailed() { disk::closing = 0; }
extern "C" void FEStateReady() {
    using namespace disk;
    if (dir >= 0)
        for (int i = 0; i < 6; i++)
            inspect(i);
    current = 0;
    ready = true;
}
extern "C" int FEStateMode(int i) { return (i < 0 || i >= 6) ? 0 : disk::modes[i].load(); }
extern "C" int FEStateLevelID(int i) { return (i < 0 || i >= 6) ? 0 : disk::levels[i].load(); }
extern "C" int FEStateStatus(int i) {
    if (i < 0 || i >= 6 || disk::dir < 0) return disk::IO;
    if (disk::writing == i) return disk::Busy;
    if (!disk::ready) return disk::Unavailable;
    return disk::errors[i];
}
extern "C" long long FEStateDate(int i) { return (i < 0 || i >= 6) ? 0 : disk::stamps[i].load(); }
extern "C" void FEStateSetStage(int stage) { disk::current = stage; }
extern "C" int FEStateCompleted() { return disk::completion.exchange(0); }
extern "C" int FEStateAsk(int i) {
    using namespace disk;
    if (i < 0 || i >= 6 || !ready) return Unavailable;
    if (writing != -1) return Busy;
    if (!states::active.load()) {
        int code = inspect(i, true);
        if (code) return code;
    }
    if (errors[i] != 0) return errors[i];
    if (states::active.load()) {
        if (current != levels[i]) return WrongStage;
        int empty = 0;
        return states::request.compare_exchange_strong(empty, -i - 1) ? 0 : Busy;
    }
    if (current != 0) return Busy;
    int empty = 0;
    return requested.compare_exchange_strong(empty, i + 1) ? 0 : Busy;
}
extern "C" int FEStateTake() { return disk::requested.exchange(0); }
extern "C" const char* FEStateMessage(int code) {
    switch (code) {
    case disk::Empty:
        return "Empty slot";
    case disk::Broken:
        return "Damaged save";
    case disk::Version:
        return "Different build";
    case disk::IO:
        return "Check save folder";
    case disk::Busy:
        return "Save in progress";
    case disk::Resource:
        return "State too large";
    case disk::Layout:
        return "Restart and retry";
    case disk::WrongStage:
        return "Load at title screen";
    case disk::Settings:
        return "Use saved video settings";
    case disk::NoSpace:
        return "Disk full";
    default:
        return "State unavailable";
    }
}
