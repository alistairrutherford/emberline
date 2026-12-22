// Full-screen water, parallax ridges and the seabed.
//
// Wrap rule: a layer that scrolls at fraction f of camera speed repeats every world * f units,
// so one lap of the camera is exactly one repeat and no layer shows a seam.

struct Frame {
    camera_x: f32,
    world_w: f32,
    half_view: vec2f,
    pixels_per_unit: f32,
    time: f32,
    darkness: f32,
    unused: f32,
    lights: array<vec4f, 8>,  // x, y, radius, strength; see MAX_LIGHTS in render/view.py
}

@group(0) @binding(0) var<uniform> frame: Frame;
@group(0) @binding(1) var<storage, read> heights: array<f32>;

const TAU = 6.2831853;

struct Varying {
    @builtin(position) clip: vec4f,
    @location(0) offset: vec2f,
}

@vertex
fn vs(@builtin(vertex_index) v: u32) -> Varying {
    let ndc = vec2f(f32((v << 1u) & 2u), f32(v & 2u)) * 2.0 - 1.0;
    return Varying(vec4f(ndc, 0.0, 1.0), ndc * frame.half_view);
}

fn hash(cell: vec2u, salt: u32) -> vec3f {
    var h = vec3u(cell, salt) * 1664525u + 1013904223u;
    h.x += h.y * h.z;
    h.y += h.z * h.x;
    h.z += h.x * h.y;
    h ^= h >> vec3u(16u);
    h.x += h.y * h.z;
    h.y += h.z * h.x;
    h.z += h.x * h.y;
    return vec3f(h & vec3u(0xffffu)) / 65535.0;
}

fn seabed(x: f32) -> f32 {
    let count = i32(arrayLength(&heights));
    let at = x / frame.world_w * f32(count);
    let i = i32(floor(at));
    let a = heights[((i % count) + count) % count];
    let b = heights[(((i + 1) % count) + count) % count];
    return mix(a, b, at - floor(at));
}

// Drifting specks. `cell` must divide the layer's repeat distance.
fn motes(offset: vec2f, f: f32, cell: f32, radius: f32, salt: u32) -> f32 {
    let p = vec2f(frame.camera_x * f + offset.x, offset.y + 2000.0) / cell;
    let base = floor(p);
    let columns = frame.world_w * f / cell;
    let column = base.x - floor(base.x / columns) * columns;
    let h = hash(vec2u(u32(column + 0.5) % u32(columns + 0.5), u32(base.y)), salt);
    let bob = 0.08 * sin(frame.time * 0.7 + h.z * TAU);
    let center = vec2f(0.2 + 0.6 * h.x, 0.25 + 0.5 * h.y + bob);
    let d = length(p - base - center) * cell;
    return (1.0 - smoothstep(radius * 0.4, radius, d)) * h.z;
}

fn cover(edge: f32, y: f32) -> f32 {
    return clamp((edge - y) * frame.pixels_per_unit + 0.5, 0.0, 1.0);
}

@fragment
fn fs(in: Varying) -> @location(0) vec4f {
    let o = in.offset;
    let y = o.y;
    let depth = clamp((y + 540.0) / 1080.0, 0.0, 1.0);
    var color = mix(vec3f(0.0015, 0.004, 0.012), vec3f(0.003, 0.016, 0.034), depth * depth);

    // Faint shafts of light from above, scrolling at 1/8 speed.
    let shaft_u = frame.camera_x / frame.world_w + (o.x + y * 0.25) / (frame.world_w * 0.125);
    let shaft = sin(shaft_u * TAU * 2.0 + frame.time * 0.05) * sin(shaft_u * TAU * 5.0 - frame.time * 0.08);
    color += vec3f(0.002, 0.010, 0.016) * max(shaft, 0.0) * depth * depth;

    color += vec3f(0.02, 0.07, 0.08) * motes(o, 0.25, 60.0, 2.0, 1u);

    // Far ridge at 1/4 speed, middle ridge at 1/2 speed.
    let far_u = (frame.camera_x + o.x / 0.25) / frame.world_w * TAU;
    let far = -215.0 + 48.0 * sin(far_u * 2.0 + 1.0) + 26.0 * sin(far_u * 5.0) + 9.0 * sin(far_u * 13.0 + 2.0);
    color = mix(color, vec3f(0.0030, 0.0115, 0.0200), cover(far, y));

    color += vec3f(0.03, 0.10, 0.11) * motes(o, 0.5, 120.0, 2.6, 2u);

    let mid_u = (frame.camera_x + o.x / 0.5) / frame.world_w * TAU;
    let mid = -300.0 + 44.0 * sin(mid_u * 3.0 + 4.0) + 24.0 * sin(mid_u * 8.0 + 1.0) + 8.0 * sin(mid_u * 21.0);
    color = mix(color, vec3f(0.0018, 0.0075, 0.0135), cover(mid, y));

    color += vec3f(0.06, 0.16, 0.16) * motes(o, 1.0, 240.0, 3.2, 3u);

    // The seabed itself, which moves with the world.
    let x = frame.camera_x + o.x;
    let top = seabed(x);
    let slope = (seabed(x + 8.0) - seabed(x - 8.0)) / 16.0;
    let below = (top - y) / sqrt(1.0 + slope * slope);
    let buried = max(below, 0.0);  // the fades below would overflow high above the seabed
    let ripple = 0.5 + 0.5 * sin(below * 0.16 + sin(x / frame.world_w * TAU * 90.0) * 1.6);
    var sand = vec3f(0.0060, 0.0090, 0.0130) * (0.55 + 0.45 * ripple) * exp(-buried / 160.0);
    sand += vec3f(0.010, 0.050, 0.050) * exp(-buried / 7.0);
    sand += vec3f(0.03, 0.12, 0.11) * motes(o, 1.0, 80.0, 3.0, 4u) * exp(-buried / 90.0);
    color = mix(color, sand, clamp(below * frame.pixels_per_unit + 0.5, 0.0, 1.0));

    // In a blackout only the light sources reveal anything.
    var glow = 0.0;
    for (var i = 0u; i < 8u; i++) {
        let light = frame.lights[i];
        let away = length(o - light.xy) / max(light.z, 1.0);
        glow += light.w * exp(-away * away);
    }
    color *= 1.0 - frame.darkness * (1.0 - min(glow, 1.0) * 1.0);
    color += vec3f(0.020, 0.011, 0.004) * min(glow, 1.0) * frame.darkness;

    return vec4f(color, 1.0);
}
