#pragma once

#include <mutex>
#include "MenuTargets.hpp"

namespace pointer {
// AppKit produces pointer events, IStudio consumes them on the game thread.
// A click supersedes hover. Never replay a click on a different page.
class Inbox {
    std::mutex lock;
    int page = 0, action = None;
    Point position{};
    float width = 0, height = 0;
public:
    void put(int kind, Point point, float w, float h) {
        std::lock_guard<std::mutex> guard(lock);
        if (!kind) {
            action = None;
            page = 0;
        } else if (page && (action == None || action == Move)) {
            action = kind;
            position = point;
            width = w;
            height = h;
        }
    }

    int take(int token, float margin, float* x, float* y) {
        std::lock_guard<std::mutex> guard(lock);
        const int kind = token && token == page ? action : None;
        action = None;
        page = token;
        if (kind) {
            Point p = logical(position, width, height, margin);
            *x = p.x;
            *y = p.y;
        }
        return kind;
    }
};
} // namespace pointer
