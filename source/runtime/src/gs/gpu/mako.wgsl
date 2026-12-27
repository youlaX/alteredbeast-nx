// SPDX-License-Identifier: GPL-3.0-or-later
// The enlarging step with MAKO (PS2_MAKO=<sharpness, percent>, gpu.cpp): the PS2's picture, 640 x 448 or less, onto the screen.
//
// The filter (fs_mako and its helpers) is MAKO's spatial_scaling.comp, github.com/eugeniosegala/MAKO, Copyright (C) 2025-2026 Eugenio
// Segala and contributors, GPL-3.0-or-later, in a fast form: five cubic samples, the middle one worked out
// from the four texels around the position, and the four at the corners, which weigh next to nothing, are left out; flat areas take the
// plain blend of these four. This file is under that licence, not the repository's.

struct Blit {
    width: u32,
    height: u32,
    current: u32,
    previous: u32,
    blend: u32,       // bit 0: the mean of two fields; from bit 8: the sharpness in percent
    out_width: u32,
    out_height: u32,
    options: u32,
}

@group(0) @binding(0) var<storage, read> pixels: array<u32>;
@group(0) @binding(1) var<uniform> blit: Blit;
@group(0) @binding(2) var picture: texture_2d<f32>;
@group(0) @binding(3) var picture_sampler: sampler;
@group(0) @binding(4) var picture_out: texture_storage_2d<rgba8unorm, write>;

const PICTURE_STEP: f32 = 1.0 / 1024.0;  // the image's texel (gpu.cpp, kMakoSize)

// The shown picture from the buffer the display step fills into an image, where the chip can blend between texels.
@compute @workgroup_size(8, 8)
fn mako_take(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= blit.width || gid.y >= blit.height) {
        return;
    }
    let at = gid.y * blit.width + gid.x;
    var c = pixels[blit.current + at] & 0xFFFFFFu;
    if ((blit.blend & 1u) != 0u) {
        let b = pixels[blit.previous + at] & 0xFFFFFFu;
        c = (c & b) + (((c ^ b) & 0xFEFEFEu) >> 1u);
    }
    textureStore(picture_out, vec2<i32>(gid.xy), unpack4x8unorm(c | 0xFF000000u));
}

struct VertexOut {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
}

@vertex
fn vs_mako(@builtin(vertex_index) i: u32) -> VertexOut {
    let p = vec2<f32>(f32((i << 1u) & 2u), f32(i & 2u));
    var o: VertexOut;
    o.position = vec4<f32>(p * 2.0 - 1.0, 0.0, 1.0);
    o.uv = vec2<f32>(p.x, 1.0 - p.y) * vec2<f32>(f32(blit.width), f32(blit.height)) - 0.5;  // in texels
    return o;
}

fn mako_luma(c: vec3<f32>) -> f32 {
    return dot(c, vec3<f32>(0.2126, 0.7152, 0.0722));
}

fn mako_weights(f: f32) -> vec4<f32> {
    let t = 0.8;
    let f2 = f * f;
    let f3 = f2 * f;
    return vec4<f32>(t * (2.0 * f2 - f - f3), 1.0 + (t - 3.0) * f2 + (2.0 - t) * f3, t * f + (3.0 - 2.0 * t) * f2 + (t - 2.0) * f3, t * (f3 - f2));
}

// (x, y): a position in the image, 0 to 1; the caller has kept it inside the picture
fn mako_at(x: f32, y: f32) -> vec3<f32> {
    return textureSampleLevel(picture, picture_sampler, vec2<f32>(x, y), 0.0).rgb;
}

@fragment
fn fs_mako(in: VertexOut) -> @location(0) vec4<f32> {
    let last = vec2<f32>(f32(blit.width), f32(blit.height)) - 1.0;
    let b = floor(in.uv);
    let f = in.uv - b;
    let a0 = vec2<i32>(clamp(b, vec2<f32>(0.0), last));
    let a1 = vec2<i32>(clamp(b + 1.0, vec2<f32>(0.0), last));
    let t00 = textureLoad(picture, a0, 0).rgb;
    let t10 = textureLoad(picture, vec2<i32>(a1.x, a0.y), 0).rgb;
    let t01 = textureLoad(picture, vec2<i32>(a0.x, a1.y), 0).rgb;
    let t11 = textureLoad(picture, a1, 0).rgb;
    let low = min(min(t00, t10), min(t01, t11));
    let high = max(max(t00, t10), max(t01, t11));
    let plain = mix(mix(t00, t10, f.x), mix(t01, t11, f.x), f.y);
    let range = high - low;
    if (max(max(range.r, range.g), range.b) < 0.03125) {
        return vec4<f32>(plain, 1.0);
    }
    let wx = mako_weights(f.x);
    let wy = mako_weights(f.y);
    let hw = wx.y + wx.z;
    let vw = wy.y + wy.z;
    let tx = wx.z / hw;
    let ty = wy.z / vw;
    let h = (clamp(vec3<f32>(b.x - 1.0, b.x + tx, b.x + 2.0), vec3<f32>(0.0), vec3<f32>(last.x)) + 0.5) * PICTURE_STEP;
    let v = (clamp(vec3<f32>(b.y - 1.0, b.y + ty, b.y + 2.0), vec3<f32>(0.0), vec3<f32>(last.y)) + 0.5) * PICTURE_STEP;
    var rec = mix(mix(t00, t10, tx), mix(t01, t11, tx), ty) * (hw * vw);
    rec += mako_at(h.y, v.x) * (hw * wy.x);
    rec += mako_at(h.x, v.y) * (wx.x * vw);
    rec += mako_at(h.z, v.y) * (wx.w * vw);
    rec += mako_at(h.y, v.z) * (hw * wy.w);
    rec = clamp(rec / (1.0 - (wx.x + wx.w) * (wy.x + wy.w)), low, high);

    let l00 = mako_luma(t00);
    let l10 = mako_luma(t10);
    let l01 = mako_luma(t01);
    let l11 = mako_luma(t11);
    let contrast = max(max(l00, l10), max(l01, l11)) - min(min(l00, l10), min(l01, l11));
    let ringing = smoothstep(0.06, 0.30, contrast);
    let base = mix(rec, plain, ringing * 0.22);
    let average = 0.25 * (t00 + t10 + t01 + t11);
    let across = abs(l10 - l00) + abs(l11 - l01);
    let down = abs(l01 - l00) + abs(l11 - l10);
    let sure = abs(across - down) / (across + down + 0.0001);
    let gain = 0.03 * f32(blit.blend >> 8u) * mix(0.18, 0.32, sure) * mix(1.0, 0.55, ringing);
    let room = 3.0 * (0.02 + contrast * 0.08);
    let sharp = clamp(base + (base - average) * gain, low - room, high + room);
    return vec4<f32>(clamp(sharp, vec3<f32>(0.0), vec3<f32>(1.0)), 1.0);
}
