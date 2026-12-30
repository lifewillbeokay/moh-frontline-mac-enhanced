#pragma once

namespace pointer {
enum Action { None, Move, Choose, Back, Previous, Next };
struct Point {
    float x, y;

    bool inside(float left, float top, float right, float bottom) const {
        return x >= left && x < right && y >= top && y < bottom;
    }
};

// Undo display.mm's centered viewport. The shell draws 448 active lines in
// a 480-line signal. In wide levels the 640-wide menu is centered in the HUD.
inline Point logical(Point p, float width, float height, float margin) {
    const float w = 640 + 2 * margin, h = margin > 0 ? 448 : 480;
    const float scale = width / w < height / h ? width / w : height / h;
    if (!(scale > 0)) return {-1, -1};
    return {320 + (p.x - width / 2) / scale, 224 + (p.y - height / 2) / scale};
}

inline int desk(Point p) {
    if (p.inside(0, 63, 148, 154)) return 1;       // soldiers
    if (p.inside(0, 157, 137, 273)) return 0;      // headphones
    if (p.inside(378, 0, 591, 126)) return 4;      // records
    if (p.inside(526, 143, 640, 268)) return 5;    // reel
    // The folder lies diagonally. Its lower half is clickable too.
    const float u = p.x + 0.8f * (p.y - 150);
    const float v = p.y - 0.37f * (p.x - 225);
    return u > 221 && u < 460 && v > 145 && v < 445 ? 2 : -1;
}

inline int options(Point p) {
    if (p.inside(8, 173, 158, 373)) return 0;
    if (p.inside(167, 272, 300, 345)) return 1;
    if (p.inside(175, 200, 285, 271)) return 2;
    if (p.inside(278, 124, 460, 270)) return 3;
    if (p.inside(370, 343, 543, 394)) return 4;
    if (p.inside(439, 264, 580, 342)) return 5;
    return -1;
}

inline int pause(Point p, bool confirm) {
    if (confirm) {
        if (p.inside(210, 232, 294, 279)) return 0;
        if (p.inside(350, 232, 425, 279)) return 1;
    } else {
        if (p.inside(27, 345, 190, 391)) return 0;
        if (p.inside(497, 345, 586, 391)) return 1;
    }
    return -1;
}
} // namespace pointer
