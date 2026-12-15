struct Params {
    viewport: vec2<f32>,
    origin: vec2<f32>,
    shape: vec4<f32>,
    motion: vec4<f32>,
    detail: vec4<f32>,
    hot: vec4<f32>,
    deep: vec4<f32>,
    accent1: vec4<f32>,
    accent2: vec4<f32>,
    accent3: vec4<f32>,
};

@group(0) @binding(0) var<uniform> params: Params;

struct VertexOutput {
    @builtin(position) position: vec4<f32>,
};

@vertex
fn vs(@builtin(vertex_index) index: u32) -> VertexOutput {
    let positions = array<vec2<f32>, 3>(
        vec2<f32>(-1.0, -1.0),
        vec2<f32>(3.0, -1.0),
        vec2<f32>(-1.0, 3.0),
    );
    var out: VertexOutput;
    out.position = vec4<f32>(positions[index], 0.0, 1.0);
    return out;
}

fn rounded_box_distance(p: vec2<f32>, half_size: vec2<f32>, radius: f32) -> f32 {
    let q = abs(p) - half_size + vec2<f32>(radius);
    return length(max(q, vec2<f32>(0.0))) + min(max(q.x, q.y), 0.0) - radius;
}

fn smooth_unit(x: f32) -> f32 {
    let t = clamp(x, 0.0, 1.0);
    return t * t * (3.0 - 2.0 * t);
}

fn album_color(position: f32) -> vec3<f32> {
    let scaled = clamp(position, 0.0, 1.0) * 4.0;
    if scaled < 1.0 {
        return mix(params.hot.rgb, params.deep.rgb, vec3<f32>(smooth_unit(scaled)));
    }
    if scaled < 2.0 {
        return mix(params.deep.rgb, params.accent1.rgb, vec3<f32>(smooth_unit(scaled - 1.0)));
    }
    if scaled < 3.0 {
        return mix(params.accent1.rgb, params.accent2.rgb, vec3<f32>(smooth_unit(scaled - 2.0)));
    }
    return mix(params.accent2.rgb, params.accent3.rgb, vec3<f32>(smooth_unit(scaled - 3.0)));
}

@fragment
fn fs(@builtin(position) fragment: vec4<f32>) -> @location(0) vec4<f32> {
    let size = params.shape.xy;
    let corner = params.shape.z;
    let notch = vec2<f32>(params.shape.w, params.detail.z);
    let p = fragment.xy - params.origin - size * 0.5;

    let hit = params.detail.w;
    let angle = atan2(p.y, p.x) * 0.159154937;
    let phase = params.motion.y;
    let wave = fract(angle + phase + 0.5);
    var color = album_color(wave);

    let parent_sdf = rounded_box_distance(p, size * 0.5, corner);
    let parent_aa = max(fwidth(parent_sdf) * 0.75, 0.75);
    var mask = 1.0 - smoothstep(-parent_aa, parent_aa, parent_sdf);
    if notch.x > 0.0 {
        let notch_offset = vec2<f32>(0.0, (notch.y - size.y) * 0.5);
        let notch_p = p - notch_offset;
        let notch_sdf = rounded_box_distance(notch_p, notch * 0.5, 8.0);
        let notch_aa = max(fwidth(notch_sdf) * 0.75, 0.75);
        mask *= smoothstep(-notch_aa, notch_aa, notch_sdf);
    }

    // Three moving angular waves shape the rim and swell on each beat.
    let ridge =
        0.5 * sin((phase + angle + 0.5) * 18.849555969 - params.motion.x * 1.4) +
        0.35 * sin((phase + angle + 0.5) * 37.699111938 + params.motion.x * 0.9) +
        0.25 * sin((phase + angle + 0.5) * 56.548667908 + params.motion.x * 2.1);
    let width = max((ridge * 5.0 + 7.0) * params.detail.x + params.motion.w * 9.0, 2.0);
    // Keep a compact inward falloff so the glow reads as a defined band rather
    // than a broad haze; SDF antialiasing still keeps its edge smooth.
    let inner_softness = clamp(width * 0.24, 1.5, 4.0);
    // Cut the transparent center with a rounded rectangle. The outer screen edge
    // stays square and flush, while the rim's inward-facing corners become round.
    let inner_half_size = max(size * 0.5 - vec2<f32>(width), vec2<f32>(1.0));
    let inner_radius = min(
        clamp(params.detail.x * 7.0, 8.0, 32.0),
        min(inner_half_size.x, inner_half_size.y)
    );
    let inner_distance = rounded_box_distance(p, inner_half_size, inner_radius);
    let rim = smoothstep(0.0, inner_softness, inner_distance);
    let pulse_gain = 0.65 + params.detail.w * 0.85;
    color = clamp(color * (1.0 + hit * 0.65), vec3<f32>(0.0), vec3<f32>(1.0));
    let alpha = clamp(mask * rim * params.detail.y * pulse_gain, 0.0, 1.0);

    // Emit premultiplied color for the overlay's alpha blend.
    return vec4<f32>(color * alpha, alpha);
}
