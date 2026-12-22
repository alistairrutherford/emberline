struct Frame {
    camera_x: f32,
    world_w: f32,
    half_view: vec2f,
    pixels_per_unit: f32,
    time: f32,
}

// Must match PARTICLE in render/sparks.py (48 bytes).
struct Particle {
    pos: vec2f,
    vel: vec2f,
    color: vec4f,
    birth: f32,
    life: f32,
    size: f32,
    drag: f32,
}

struct Varying {
    @builtin(position) clip: vec4f,
    @location(0) corner: vec2f,
    @location(1) @interpolate(flat) light: vec3f,
}

@group(0) @binding(0) var<uniform> frame: Frame;
@group(0) @binding(1) var<storage, read> particles: array<Particle>;

@vertex
fn vs(@builtin(vertex_index) v: u32, @builtin(instance_index) i: u32) -> Varying {
    let p = particles[i];
    let age = max(frame.time - p.birth, 0.0);
    var out: Varying;
    if age >= p.life {
        out.clip = vec4f(2.0, 2.0, 0.0, 1.0);  // off screen and zero-sized
        return out;
    }
    let slowing = exp(-p.drag * age);
    var at = p.pos + p.vel * (1.0 - slowing) / p.drag;
    // A gentle swirl, as if the water were moving.
    let swirl = f32(i) * 2.399 + age * 3.0;
    at += vec2f(cos(swirl), sin(swirl * 1.3)) * age * 9.0;

    let half_ring = frame.world_w * 0.5;
    let away = at.x - frame.camera_x + half_ring;
    at.x = away - floor(away / frame.world_w) * frame.world_w - half_ring;

    let velocity = p.vel * slowing;
    let speed = length(velocity);
    let along = select(vec2f(1.0, 0.0), velocity / max(speed, 0.001), speed > 1.0);
    let fade = 1.0 - age / p.life;
    let size = max(p.size * (0.35 + 0.65 * fade), 1.2 / frame.pixels_per_unit);
    let corner = vec2f(f32(v & 1u), f32(v >> 1u)) * 2.0 - 1.0;
    let local = corner * vec2f(size * (1.0 + speed * 0.004), size);
    at += along * local.x + vec2f(-along.y, along.x) * local.y;

    out.clip = vec4f(at / frame.half_view, 0.0, 1.0);
    out.corner = corner;
    out.light = p.color.rgb * p.color.a * fade * 1.3;
    return out;
}

@fragment
fn fs(in: Varying) -> @location(0) vec4f {
    let falloff = max(1.0 - dot(in.corner, in.corner), 0.0);
    return vec4f(in.light * falloff * falloff, 0.0);
}
