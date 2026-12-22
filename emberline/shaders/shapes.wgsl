struct Frame {
    camera_x: f32,
    world_w: f32,
    half_view: vec2f,
    pixels_per_unit: f32,
    time: f32,
}

// Must match INSTANCE in render/shapes.py (48 bytes).
struct Instance {
    pos: vec2f,  // relative to the camera
    size: vec2f,
    rot: f32,
    kind: u32,
    glow: f32,
    level: f32,
    color: vec4f,
}

struct Varying {
    @builtin(position) clip: vec4f,
    @location(0) local: vec2f,
    @location(1) @interpolate(flat) index: u32,
}

@group(0) @binding(0) var<uniform> frame: Frame;
@group(0) @binding(1) var<storage, read> instances: array<Instance>;

@vertex
fn vs(@builtin(vertex_index) v: u32, @builtin(instance_index) i: u32) -> Varying {
    let s = instances[i];
    let corner = vec2f(f32(v & 1u), f32(v >> 1u)) * 2.0 - 1.0;
    let local = corner * (s.size + s.glow + 2.0 / frame.pixels_per_unit);
    let c = cos(s.rot);
    let n = sin(s.rot);
    let world = s.pos + vec2f(local.x * c - local.y * n, local.x * n + local.y * c);
    var out: Varying;
    out.clip = vec4f(world / frame.half_view, 0.0, 1.0);
    out.local = local;
    out.index = i;
    return out;
}

fn sd_circle(p: vec2f, r: f32) -> f32 {
    return length(p) - r;
}

fn sd_segment(p: vec2f, a: vec2f, b: vec2f, r: f32) -> f32 {
    let ab = b - a;
    let h = clamp(dot(p - a, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0);
    return length(p - a - ab * h) - r;
}

// A crescent-winged craft around a round core, facing +x.
fn sd_courier(p: vec2f, s: vec2f) -> f32 {
    let q = vec2f(p.x, p.y * s.x / s.y);
    let wing = max(sd_circle(q, s.x), -sd_circle(q + vec2f(s.x * 0.62, 0.0), s.x * 0.95));
    let core = sd_circle(p + vec2f(s.x * 0.08, 0.0), s.y * 0.30);
    return min(wing * s.y / s.x, core);
}

// A domed bell with a rippling hem and a tether to the seabed.
fn sd_lantern(p: vec2f, s: vec2f, phase: f32) -> f32 {
    let q = p - vec2f(0.0, s.y * 0.25);
    let hem = sin(p.x / s.x * 11.0 + phase) * s.y * 0.05 - s.y * 0.18;
    let bell = max(sd_circle(q, s.x * 0.95), hem - q.y);
    let sway = sin(p.y / s.y * 5.0 + phase) * s.x * 0.07;
    let tether = sd_segment(p - vec2f(sway, 0.0), vec2f(0.0), vec2f(0.0, -s.y * 0.95), 1.6);
    return min(bell, tether * 0.8);
}

// Three curling arms around an open mouth.
fn sd_siphon(p: vec2f, s: vec2f) -> f32 {
    let r = length(p);
    let sector = 2.0943951;
    let a = atan2(p.y, p.x) + r / s.x * 1.5;
    let folded = a - sector * round(a / sector);
    let q = vec2f(cos(folded), sin(folded)) * r;
    let arm = sd_segment(q, vec2f(s.x * 0.3, 0.0), vec2f(s.x * 0.88, 0.0), s.x * 0.10) * 0.7;
    return min(arm, abs(r - s.x * 0.34) - s.x * 0.10);
}

// A slim spindle with a swept collar, facing +x.
fn sd_needler(p: vec2f, s: vec2f) -> f32 {
    let taper = 1.0 - clamp(abs(p.x) / s.x, 0.0, 1.0);
    let spindle = max(abs(p.y) - s.y * 0.42 * sqrt(taper), abs(p.x) - s.x) * 0.7;
    let q = vec2f(p.x + s.x * 0.15, abs(p.y));
    let collar = sd_segment(q, vec2f(0.0, s.y * 0.4), vec2f(-s.x * 0.45, s.y * 0.92), 2.4);
    return min(spindle, collar);
}

// A bobbin: two rims joined by crossed strands.
fn sd_weaver(p: vec2f, s: vec2f) -> f32 {
    let rims = sd_segment(vec2f(p.x, abs(p.y)), vec2f(-s.x * 0.7, s.y * 0.85), vec2f(s.x * 0.7, s.y * 0.85), 4.0);
    let q = abs(p);
    let strands = sd_segment(q, vec2f(0.0), vec2f(s.x * 0.6, s.y * 0.85), 2.2);
    return min(min(rims, strands), sd_circle(p, s.x * 0.24));
}

// A ruffled anemone whose centre opens as it breathes in.
fn sd_bellmaw(p: vec2f, s: vec2f, open: f32) -> f32 {
    let r = length(p);
    let a = atan2(p.y, p.x);
    let ruffle = s.x * (0.84 + 0.13 * cos(a * 9.0 + frame.time) * (0.4 + 0.6 * open));
    let hole = s.x * (0.16 + 0.42 * open);
    return max(r - ruffle, hole - r) * 0.75;
}

// A leaf-shaped fish with a notched tail, facing +x.
fn sd_fish(p: vec2f, s: vec2f) -> f32 {
    let body = length(vec2f((p.x - s.x * 0.2) * s.y / s.x, p.y * 1.5)) - s.y * 0.8;
    let tail = sd_segment(vec2f(p.x, abs(p.y)), vec2f(-s.x * 0.5, 0.0), vec2f(-s.x * 0.92, s.y * 0.7), 1.6);
    return min(body, tail);
}

// Four long arms winding into a dark eye.
fn sd_undertow(p: vec2f, s: vec2f) -> f32 {
    let r = max(length(p), 1.0);
    let sector = 1.5707963;
    let a = atan2(p.y, p.x) + 1.9 * log(r / s.x) + frame.time * 2.6;
    let folded = a - sector * round(a / sector);
    let width = 0.20 * r * (1.0 - r / s.x);
    return max(max(abs(folded) * r * 0.45 - width, r - s.x), s.x * 0.16 - r);
}

// Position on the ring, so each lantern keeps its own rhythm as the camera moves.
fn ring_x(x: f32) -> f32 {
    let at = x + frame.camera_x;
    return at - floor(at / frame.world_w) * frame.world_w;
}

fn distance_to(s: Instance, p: vec2f) -> f32 {
    switch s.kind {
        case 1u: {
            let reach = max(s.size.x - s.size.y, 0.0);
            return sd_segment(p, vec2f(-reach, 0.0), vec2f(reach, 0.0), s.size.y);
        }
        case 2u: { return abs(sd_circle(p, s.size.x - 1.5)) - 1.5; }
        case 3u: { return sd_courier(p, s.size); }
        case 4u: { return sd_lantern(p, s.size, frame.time * 2.0 + ring_x(s.pos.x)); }
        case 5u: { return sd_siphon(p, s.size); }
        case 6u: {
            let q = abs(p) - s.size;
            return max(q.x, q.y);
        }
        case 7u: { return sd_needler(p, s.size); }
        case 8u: { return sd_weaver(p, s.size); }
        case 9u: { return sd_bellmaw(p, s.size, s.level); }
        case 10u: { return sd_fish(p, s.size); }
        case 11u: { return sd_undertow(p, s.size); }
        default: { return sd_circle(p, s.size.x); }
    }
}

@fragment
fn fs(in: Varying) -> @location(0) vec4f {
    let s = instances[in.index];
    let d = distance_to(s, in.local);
    let fill = clamp(0.5 - d * frame.pixels_per_unit, 0.0, 1.0) * s.color.a;
    var halo = 0.0;
    if s.glow > 0.0 {
        let falloff = clamp(1.0 - max(d, 0.0) / s.glow, 0.0, 1.0);
        halo = falloff * falloff * falloff * 0.45 * s.color.a;
    }

    var body = s.color.rgb;
    if s.kind == 4u {
        // The bell is translucent; its ember shows how much light is left.
        let heart = length(in.local - vec2f(0.0, s.size.y * 0.32)) / s.size.x;
        body = body * (0.07 + s.level * (0.25 + 1.5 * exp(-heart * heart * 9.0)));
        halo = halo * s.level;
    }
    // Premultiplied: the fill covers what is behind it, the halo only adds light.
    return vec4f(body * fill + s.color.rgb * halo * (1.0 - fill), fill);
}
