// A set of the 16384 blocks (256 bytes) of video memory, and the blocks of a box of pixels. Whole pages at once: block by block it was the
// largest single cost of drawing in Altered Beast (44 write-backs a picture, 6.4 million instructions on the Switch).
#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>

namespace ps2::gs::gpu {

struct BlockSet {
    std::uint64_t w[256] = {};
    void set32(std::uint32_t first, std::uint32_t bits) {  // 32 blocks from `first` on, around the end of the memory
        const std::uint32_t at = (first >> 6) & 255u, by = first & 63u;
        w[at] |= static_cast<std::uint64_t>(bits) << by;
        if (by > 32u) w[(at + 1u) & 255u] |= static_cast<std::uint64_t>(bits) >> (64u - by);
    }
    // The blocks first .. last (the numbers may run past the end of the memory)
    void add(std::uint64_t first, std::uint64_t last) {
        for (std::uint64_t i = first >> 6; i <= last >> 6; ++i) {
            std::uint64_t m = ~0ull;
            if (i == first >> 6) m &= ~0ull << (first & 63u);
            if (i == last >> 6) m &= ~0ull >> (63u - (last & 63u));
            w[i & 255u] |= m;
        }
    }
    bool any() const {
        std::uint64_t v = 0;
        for (const std::uint64_t x : w) v |= x;
        return v != 0;
    }
    bool meets(const BlockSet &o) const {
        std::uint64_t v = 0;
        for (int i = 0; i < 256; ++i) v |= w[i] & o.w[i];
        return v != 0;
    }
    // Any of the blocks first .. last (last - first < 16384; the numbers may run past the end of the memory)
    bool meets(std::uint64_t first, std::uint64_t last) const {
        for (std::uint64_t i = first >> 6; i <= last >> 6; ++i) {
            std::uint64_t m = ~0ull;
            if (i == first >> 6) m &= ~0ull << (first & 63u);
            if (i == last >> 6) m &= ~0ull >> (63u - (last & 63u));
            if (w[i & 255u] & m) return true;
        }
        return false;
    }
    void take_out(const BlockSet &o) {
        for (int i = 0; i < 256; ++i) w[i] &= ~o.w[i];
    }
};

// Where the 32 blocks of a page lie (BlockCells of gpu.cpp), as the blocks of each column and row
struct PageGrid {
    std::uint32_t col[16] = {}, row[16] = {};
    template <class Cells> explicit PageGrid(const Cells &t) {
        for (std::uint32_t k = 0; k < 32; ++k) col[t.x[k] / t.bw] |= 1u << k, row[t.y[k] / t.bh] |= 1u << k;
    }
    // The blocks of one direction for the pixels a .. b (from the page's corner, a <= b): those touched and those covered whole
    static void span(const std::uint32_t *of, int a, int b, int size, int cell, std::uint32_t &touched, std::uint32_t &whole) {
        touched = whole = 0;
        for (int i = 0, n = size / cell; i < n; ++i) {
            const int lo = i * cell, hi = lo + cell - 1;
            if (lo > b || hi < a) continue;
            touched |= of[i];
            if (lo >= a && hi <= b) whole |= of[i];
        }
    }
};

// The blocks of a box: all it touches, and those it covers whole
template <class Cells> void box_blocks(const Cells &t, std::uint32_t bp, std::uint32_t fbw, int x0, int y0, int x1, int y1, BlockSet &touched, BlockSet &whole,
                                      const PageGrid &grid) {
    const int pw = static_cast<int>(t.pw), ph = static_cast<int>(t.ph), bw = static_cast<int>(t.bw), bh = static_cast<int>(t.bh);
    const int per_row = std::max(1, static_cast<int>(fbw) * 64 / pw);
    std::uint32_t ct[64], cw[64];
    const int first = x0 / pw, last = x1 / pw;
    for (int from = first; from <= last; from += 64) {
        const int to = std::min(last, from + 63);
        for (int px = from; px <= to; ++px) PageGrid::span(grid.col, x0 - px * pw, x1 - px * pw, pw, bw, ct[px - from], cw[px - from]);
        for (int py = y0 / ph; py <= y1 / ph; ++py) {
            std::uint32_t rt, rw;
            PageGrid::span(grid.row, y0 - py * ph, y1 - py * ph, ph, bh, rt, rw);
            for (int px = from; px <= to; ++px) {
                const std::uint32_t at = (bp + static_cast<std::uint32_t>(py * per_row + px) * 32u) & 16383u;
                touched.set32(at, ct[px - from] & rt);
                whole.set32(at, cw[px - from] & rw);
            }
        }
    }
}

}
