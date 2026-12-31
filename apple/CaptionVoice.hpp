#pragma once

extern "C" bool EnhancedMissionEnabled();

namespace captions {
struct Voice {
    int patch, rate, samples, handle;
};
extern Voice current;

// The original metadata callback doesn't carry the chosen patch. Keep its
// signature intact, including nested callbacks and calls from other sources.
struct Playing {
    Voice outer;
    Playing(int patch, int rate, int samples, int handle) : outer(current) {
        current = {patch, rate, samples, handle};
    }
    ~Playing() { current = outer; }
};
void start(int stage);
void clear();
}
