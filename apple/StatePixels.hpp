// The previous capture in a two-frame pose comparison can belong to a prior
// launch. Its texture is new even when all mip bytes are identical. Preserve
// the quick identity check for all within-process comparisons.
static bool samePixels(id<MTLTexture> a, id<MTLTexture> b) {
    if (!a || !b || a.width != b.width || a.height != b.height || a.mipmapLevelCount != b.mipmapLevelCount ||
        a.pixelFormat != b.pixelFormat || a.pixelFormat != MTLPixelFormatRGBA8Unorm ||
        a.storageMode == MTLStorageModePrivate)
        return false;
    unsigned w = a.width, h = a.height;
    std::unique_ptr<uint8_t[]> buf(new (std::nothrow) uint8_t[w * h * 8]);
    if (!buf) return false;
    for (unsigned level = 0; level < a.mipmapLevelCount; ++level) {
        auto region = MTLRegionMake2D(0, 0, w, h);
        auto n = w * h * 4;
        auto* p = buf.get();
        [a getBytes:p bytesPerRow:w * 4 fromRegion:region mipmapLevel:level];
        [b getBytes:p + n bytesPerRow:w * 4 fromRegion:region mipmapLevel:level];
        if (std::memcmp(p, p + n, n)) return false;
        w = std::max(1u, w / 2);
        h = std::max(1u, h / 2);
    }
    return true;
}
