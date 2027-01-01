import unittest

from native import check_cpp


class StateFileTests(unittest.TestCase):
    def test_commit_restore_and_failure_paths(self) -> None:
        check_cpp(r"""
#include <algorithm>
#include <atomic>
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <CommonCrypto/CommonHMAC.h>
#include <dirent.h>
#include <dispatch/dispatch.h>
#include <fcntl.h>
#include <mach-o/loader.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace states {
std::atomic<bool> active;
std::atomic<int> request;
}
struct Image {
    mach_header_64 header{};
    uuid_command id{};
    Image() { header.ncmds = 1; id.cmd = LC_UUID; }
} host, game;
uintptr_t g_nativeImageBase = uintptr_t(&game);
uintptr_t FEStateHostBase() { return uintptr_t(&host); }
#include "StateFiles.hpp"

int main() {
    using namespace disk;
    assert(mkdir("states",0700) == 0);
    assert(FEStateConfigure("states",12));
    assert(FEStateStatus(0) == Unavailable);
    FEStateReady();
    assert(FEStateAsk(0) == Empty && FEStateTake() == 0);
    assert(!campaign(15) && !campaign(71) && campaign(54));
    FEStateSetStage(62);
    {
        Temp t(0);
        Seal s = seal(0);
        char bytes[256]{};
        assert(write(t.fd,&s,sizeof s) == sizeof s);
        assert(write(t.fd,bytes,sizeof bytes) == sizeof bytes);
        t.commit(0);
    }
    FEStateReady();
    assert(FEStateStatus(0) == 0 && FEStateLevelID(0) == 62 && FEStateDate(0) > 0);
    assert(FEStateAsk(0) == 0 && FEStateTake() == 1 && FEStateTake() == 0);
    states::active = true;
    FEStateSetStage(61);
    assert(FEStateAsk(0) == WrongStage && states::request == 0);
    FEStateSetStage(62);
    assert(FEStateAsk(0) == 0 && states::request == -1);
    states::active = false;
    writing = 0;
    assert(FEStateStatus(0) == Busy && FEStateAsk(0) == Busy);
    writing = -1;
    try {
        Temp empty(0);
        empty.commit(0);
        assert(false);
    } catch(int error) { assert(error == Resource); }
    assert(inspect(0,true) == 0);
    ++game.id.uuid[0];
    assert(inspect(0) == Version);
    --game.id.uuid[0];
    ++video;
    assert(inspect(0,true) == Settings && FEStateMode(0) == 12);
    --video;
    FD slot(openat(dir,"state-0.fls",O_WRONLY));
    assert(pwrite(slot.fd,"x",1,150) == 1);
    assert(inspect(0,true) == Broken);
    assert(ftruncate(slot.fd,128) == 0 && inspect(0) == Broken);
    assert(symlinkat("state-0.fls",dir,"state-1.fls") == 0 && inspect(1) == IO);
    FEStateDrain();
    assert(unlinkat(dir,".state-key",0) == 0);
    close(dir);
    assert(!FEStateConfigure("states",12));
    assert(access("states/.state-key",F_OK) && errno == ENOENT);
}
""", "-Wno-deprecated-declarations")
