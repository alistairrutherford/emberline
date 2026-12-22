// Bloom by repeated halving and doubling, then tone mapping.

@group(0) @binding(0) var smooth_sampler: sampler;
@group(0) @binding(1) var source: texture_2d<f32>;
@group(0) @binding(2) var bloom: texture_2d<f32>;
@group(0) @binding(3) var<uniform> strength: vec4f;  // x: bloom amount

struct Varying {
    @builtin(position) clip: vec4f,
    @location(0) uv: vec2f,
}

@vertex
fn vs(@builtin(vertex_index) v: u32) -> Varying {
    let uv = vec2f(f32((v << 1u) & 2u), f32(v & 2u));
    return Varying(vec4f(uv.x * 2.0 - 1.0, 1.0 - uv.y * 2.0, 0.0, 1.0), uv);
}

fn tap(uv: vec2f) -> vec3f {
    return textureSampleLevel(source, smooth_sampler, uv, 0.0).rgb;
}

fn shrink(uv: vec2f) -> vec3f {
    let d = 1.0 / vec2f(textureDimensions(source));
    return (tap(uv) * 4.0 + tap(uv + d) + tap(uv - d) + tap(uv + vec2f(d.x, -d.y))
        + tap(uv + vec2f(-d.x, d.y))) / 8.0;
}

// First step: keep only what is bright, with a soft knee so nothing pops.
@fragment
fn fs_bright(in: Varying) -> @location(0) vec4f {
    let color = min(shrink(in.uv), vec3f(4.0));
    let peak = max(color.r, max(color.g, color.b));
    return vec4f(color * smoothstep(0.35, 1.1, peak), 1.0);
}

@fragment
fn fs_shrink(in: Varying) -> @location(0) vec4f {
    return vec4f(shrink(in.uv), 1.0);
}

@fragment
fn fs_grow(in: Varying) -> @location(0) vec4f {
    let d = 0.5 / vec2f(textureDimensions(source));
    var sum = tap(in.uv + vec2f(-2.0 * d.x, 0.0)) + tap(in.uv + vec2f(2.0 * d.x, 0.0));
    sum += tap(in.uv + vec2f(0.0, -2.0 * d.y)) + tap(in.uv + vec2f(0.0, 2.0 * d.y));
    sum += (tap(in.uv + d) + tap(in.uv - d) + tap(in.uv + vec2f(d.x, -d.y)) + tap(in.uv + vec2f(-d.x, d.y))) * 2.0;
    return vec4f(sum / 12.0, 1.0);
}

@fragment
fn fs_combine(in: Varying) -> @location(0) vec4f {
    // The cap keeps a screen full of explosions from hiding what is dangerous.
    let glow = min(textureSampleLevel(bloom, smooth_sampler, in.uv, 0.0).rgb * strength.x, vec3f(0.40));
    let color = tap(in.uv) + glow;
    // Unchanged up to 0.8, then rolls off towards white.
    let over = max(color - 0.8, vec3f(0.0));
    return vec4f(min(color, vec3f(0.8)) + 0.2 * (1.0 - exp(-over / 0.2 * 0.6)), 1.0);
}
