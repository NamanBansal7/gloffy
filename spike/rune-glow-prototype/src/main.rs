#![forbid(unsafe_code)]

use std::io::{BufRead, BufReader};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::Instant;

use rune::compose::{Compositor, DeviceKey, Frame};
use rune::{
    Align, App, AppSpec, Color, Cx, Edge, El, Stagger, TextStyle, Transition, Tx, WindowOptions,
    WindowSpec, col, row, text,
};
use rune_fx::rgb;
use serde_json::Value;

#[derive(Clone)]
struct OverlayData {
    current: String,
    next: String,
    line_id: u64,
    active_word: usize,
    lyric_color: String,
    lyric_font_size: f32,
    lyric_position: String,
    lyric_transition: String,
    colors: Vec<String>,
    glow_enabled: bool,
    intensity: f32,
    position: String,
    width_px: f32,
    beat_strength: f32,
    beat_at: Instant,
    beat_period: f32,
    track: String,
    artist: String,
    playing: bool,
}

impl Default for OverlayData {
    fn default() -> Self {
        Self {
            current: String::new(),
            next: String::new(),
            line_id: 0,
            active_word: 0,
            lyric_color: "#ffffff".into(),
            lyric_font_size: 30.0,
            lyric_position: "bottom".into(),
            lyric_transition: "cascade".into(),
            colors: vec![
                "#f044b8".into(),
                "#725bff".into(),
                "#38d6c5".into(),
                "#ffd166".into(),
                "#ff6b6b".into(),
            ],
            glow_enabled: true,
            intensity: 0.7,
            position: "both".into(),
            width_px: 8.0,
            beat_strength: 0.0,
            beat_at: Instant::now(),
            beat_period: 0.5,
            track: String::new(),
            artist: String::new(),
            playing: false,
        }
    }
}

struct State {
    shared: Arc<Mutex<OverlayData>>,
    revision: Arc<AtomicU64>,
    quit: Arc<AtomicBool>,
    seen_revision: u64,
}

static GLOBALS: OnceLock<(Arc<Mutex<OverlayData>>, Arc<AtomicU64>, Arc<AtomicBool>)> =
    OnceLock::new();

impl State {
    fn new() -> Self {
        let (shared, revision, quit) = GLOBALS.get().expect("sidecar state initialized");
        Self {
            shared: shared.clone(),
            revision: revision.clone(),
            quit: quit.clone(),
            seen_revision: 0,
        }
    }
}

fn color_from_hex(value: &str) -> Color {
    let value = value.trim_start_matches('#');
    if value.len() != 6 {
        return Color::WHITE;
    }
    let component =
        |start| u8::from_str_radix(&value[start..start + 2], 16).unwrap_or(255) as f32 / 255.0;
    Color {
        r: component(0),
        g: component(2),
        b: component(4),
        a: 1.0,
    }
}

fn apply_message(data: &mut OverlayData, message: &Value) -> bool {
    let Some(kind) = message.get("type").and_then(Value::as_str) else {
        return false;
    };
    match kind {
        "track" => {
            let track = message["track"].as_str().unwrap_or_default();
            let artist = message["artist"].as_str().unwrap_or_default();
            let playing = message["playing"].as_bool().unwrap_or(false);
            data.track = track.to_owned();
            data.artist = artist.to_owned();
            data.playing = playing;
            if !data.playing {
                data.current.clear();
                data.next.clear();
            }
        }
        "lyric" => {
            let current = message["current"].as_str().unwrap_or_default();
            let next = message["next"].as_str().unwrap_or_default();
            data.active_word = message["active_word"].as_u64().unwrap_or(0) as usize;
            if data.current != current {
                data.line_id = data.line_id.wrapping_add(1);
                data.current = current.to_owned();
            }
            data.next = next.to_owned();
        }
        "palette" | "settings" => {
            if let Some(colors) = message["colors"].as_array() {
                let parsed: Vec<String> = colors
                    .iter()
                    .filter_map(Value::as_str)
                    .map(str::to_owned)
                    .collect();
                if !parsed.is_empty() {
                    data.colors = parsed;
                }
            }
            if kind == "settings" {
                data.position = message["position"].as_str().unwrap_or("both").to_owned();
                data.width_px = message["width_px"].as_f64().unwrap_or(8.0) as f32;
                data.intensity = message["intensity"].as_f64().unwrap_or(0.7) as f32;
                data.lyric_color = message["lyric_color"]
                    .as_str()
                    .unwrap_or("#ffffff")
                    .to_owned();
                data.lyric_font_size = message["lyric_font_size"].as_f64().unwrap_or(30.0) as f32;
                data.lyric_position = message["lyric_position"]
                    .as_str()
                    .unwrap_or("bottom")
                    .to_owned();
                data.lyric_transition = normalize_lyric_transition(
                    message["lyric_transition"].as_str().unwrap_or("cascade"),
                )
                .to_owned();
                println!(
                    "[RuneOverlay] Lyric transition set to '{}'",
                    data.lyric_transition
                );
                data.glow_enabled = message["enabled"].as_bool().unwrap_or(true);
            }
        }
        "beat" => {
            data.beat_strength = message["strength"].as_f64().unwrap_or(0.0).clamp(0.0, 1.0) as f32;
            let interval = data.beat_at.elapsed().as_secs_f32();
            if (0.25..=1.5).contains(&interval) {
                data.beat_period = (data.beat_period * 0.6 + interval * 0.4).clamp(0.25, 1.5);
            }
            data.beat_at = Instant::now();
            println!(
                "[RuneOverlay] Beat received strength={:.2} period={:.2}s",
                data.beat_strength, data.beat_period
            );
        }
        "clear" => {
            data.current.clear();
            data.next.clear();
            data.playing = false;
        }
        "quit" => return false,
        _ => return false,
    }
    true
}

fn normalize_lyric_transition(value: &str) -> &str {
    match value {
        "cascade" | "wall" | "blur" | "fisheye" => value,
        _ => "cascade",
    }
}

fn current_lyric(data: &OverlayData) -> El {
    let line_key = format!("lyric-current-{}", data.line_id);
    let words: Vec<&str> = data.current.split_whitespace().collect();
    let active_word = data.active_word.min(words.len().saturating_sub(1));
    let stagger = Stagger::new(0.035);
    let word_els = words.iter().enumerate().map(|(index, word)| {
        let is_active = index == active_word;
        let has_been_sung = index <= active_word;
        let color = if has_been_sung && !data.colors.is_empty() {
            let palette_color = color_from_hex(&data.colors[index % data.colors.len()]);
            palette_color.alpha(if is_active { 1.0 } else { 0.7 })
        } else {
            color_from_hex(&data.lyric_color).alpha(0.48)
        };
        let font_size = data.lyric_font_size + if is_active { 2.0 } else { 0.0 };
        let weight = if is_active { 780.0 } else { 650.0 };
        let element = text((*word).to_owned())
            .key(format!("{}-word-{index}", line_key))
            .font(TextStyle::new(font_size, weight))
            .color(color);

        if data.lyric_transition == "cascade" {
            element
                .transition(
                    Transition::offset(0.0, 14.0)
                        .combined(Transition::scale(0.95))
                        .combined(Transition::opacity()),
                )
                .enter_delay(stagger.delay(index, words.len()))
        } else {
            element
        }
    });
    let line = row()
        .key(line_key.clone())
        .w_full()
        .center()
        .flex_wrap()
        .gap(7.0)
        .children(word_els);

    match data.lyric_transition.as_str() {
        "blur" => line.transition(Transition::blur_replace()),
        "wall" => line.transition(Transition::push(Edge::Bottom).combined(Transition::scale(0.96))),
        "fisheye" => line.transition(Transition::scale(0.90)),
        _ => line.transition(Transition::opacity()),
    }
}

fn view(state: &State, _: &mut Cx<State>) -> El {
    let data = state.shared.lock().unwrap().clone();
    let current = current_lyric(&data);
    let wall_angle = if data.lyric_transition == "wall" {
        if data.line_id % 2 == 0 { 0.008 } else { -0.008 }
    } else {
        0.0
    };
    let current = col()
        .key("lyric-current-motion")
        .w_full()
        .center()
        .rotate(wall_angle)
        .child(current);
    let next = text(data.next)
        .key(format!("lyric-next-{}", data.line_id))
        .font(TextStyle::new(18.0, 450.0))
        .color(color_from_hex(&data.lyric_color).alpha(0.5))
        .align(Align::Center)
        .transition(Transition::opacity());
    let lyrics = col()
        .w_full()
        .center()
        .gap(7.0)
        .py(44.0)
        .child(current)
        .child(next);
    let layout = col().w_full().h_full();
    match data.lyric_position.as_str() {
        "top" => layout.justify_start().child(lyrics),
        "center" => layout.center().child(lyrics),
        _ => layout.justify_end().child(lyrics),
    }
}

fn poll(state: &mut State, _now: f64, tx: &mut Tx) -> bool {
    if state.quit.load(Ordering::Acquire) {
        tx.close_window();
        return true;
    }
    let revision = state.revision.load(Ordering::Acquire);
    let changed = revision != state.seen_revision;
    state.seen_revision = revision;
    if changed {
        // NDJSON updates arrive through poll rather than a window input handler. Mark them
        // animated so keyed lyric replacements play their entrance/exit transitions.
        tx.animated();
    }
    changed
}

#[derive(Default)]
struct GlowFx {
    renderer: Option<(DeviceKey, wgpu::TextureFormat, PlasmaRimRenderer)>,
    shared: Option<Arc<Mutex<OverlayData>>>,
    logged_first_frame: bool,
    motion_time: f32,
    last_frame_at: Option<Instant>,
}

struct PlasmaRimRenderer {
    pipeline: wgpu::RenderPipeline,
    bind_group: wgpu::BindGroup,
    uniforms: wgpu::Buffer,
}

impl PlasmaRimRenderer {
    fn new(device: &wgpu::Device, format: wgpu::TextureFormat) -> Self {
        let layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("Plasma rim uniforms"),
            entries: &[wgpu::BindGroupLayoutEntry {
                binding: 0,
                visibility: wgpu::ShaderStages::FRAGMENT,
                ty: wgpu::BindingType::Buffer {
                    ty: wgpu::BufferBindingType::Uniform,
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                count: None,
            }],
        });
        let uniforms = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("Plasma rim frame values"),
            size: (36 * std::mem::size_of::<f32>()) as u64,
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let bind_group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("Plasma rim bind group"),
            layout: &layout,
            entries: &[wgpu::BindGroupEntry {
                binding: 0,
                resource: uniforms.as_entire_binding(),
            }],
        });
        let pipeline_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("Plasma rim pipeline layout"),
            bind_group_layouts: &[Some(&layout)],
            immediate_size: 0,
        });
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("Plasma rim shader"),
            source: wgpu::ShaderSource::Wgsl(include_str!("plasma_rim.wgsl").into()),
        });
        let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("Plasma rim pipeline"),
            layout: Some(&pipeline_layout),
            vertex: wgpu::VertexState {
                module: &shader,
                entry_point: Some("vs"),
                compilation_options: Default::default(),
                buffers: &[],
            },
            primitive: wgpu::PrimitiveState::default(),
            depth_stencil: None,
            multisample: Default::default(),
            fragment: Some(wgpu::FragmentState {
                module: &shader,
                entry_point: Some("fs"),
                compilation_options: Default::default(),
                targets: &[Some(wgpu::ColorTargetState {
                    format,
                    blend: Some(wgpu::BlendState::PREMULTIPLIED_ALPHA_BLENDING),
                    write_mask: wgpu::ColorWrites::ALL,
                })],
            }),
            multiview_mask: None,
            cache: None,
        });
        Self {
            pipeline,
            bind_group,
            uniforms,
        }
    }

    fn render(
        &self,
        queue: &wgpu::Queue,
        encoder: &mut wgpu::CommandEncoder,
        target: &wgpu::TextureView,
        values: [f32; 36],
    ) {
        queue.write_buffer(&self.uniforms, 0, bytemuck::cast_slice(&values));
        let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some("Plasma rim pass"),
            color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                view: target,
                depth_slice: None,
                resolve_target: None,
                ops: wgpu::Operations {
                    load: wgpu::LoadOp::Load,
                    store: wgpu::StoreOp::Store,
                },
            })],
            depth_stencil_attachment: None,
            timestamp_writes: None,
            occlusion_query_set: None,
            multiview_mask: None,
        });
        pass.set_pipeline(&self.pipeline);
        pass.set_bind_group(0, &self.bind_group, &[]);
        pass.draw(0..3, 0..1);
    }
}

/// Pack uniforms in the exact order of `Params` in `plasma_rim.wgsl`:
/// viewport, origin, shape, motion, detail, then five palette colors.
fn plasma_rim_uniforms(
    viewport: [f32; 2],
    bounds: [f32; 4],
    corner: f32,
    time: f32,
    phase: f32,
    beat: f32,
    thickness: f32,
    intensity: f32,
    colors: [[f32; 3]; 5],
) -> [f32; 36] {
    let mut values = [0.0; 36];
    values[..16].copy_from_slice(&[
        viewport[0],
        viewport[1],
        bounds[0],
        bounds[1],
        bounds[2],
        bounds[3],
        corner,
        0.0, // shape.w: notch width (unused)
        time,
        phase,
        0.5,                                    // motion.z: color balance
        0.55 + beat * 2.8,                      // motion.w: beat-driven bloom
        thickness.clamp(0.5, 4.0) + beat * 1.1, // detail.x: beat-driven rim thickness
        intensity.clamp(0.0, 1.0),              // detail.y: opacity
        0.0,                                    // detail.z: notch height (unused)
        beat.clamp(0.0, 1.0),                   // detail.w: beat pulse
    ]);
    for (index, color) in colors.iter().enumerate() {
        let offset = 16 + index * 4;
        values[offset..offset + 4].copy_from_slice(&[color[0], color[1], color[2], 1.0]);
    }
    values
}

fn parse_palette(colors: &[String]) -> [[f32; 3]; 5] {
    const FALLBACKS: [u32; 5] = [0xf044b8, 0x725bff, 0x38d6c5, 0xffd166, 0xff6b6b];
    std::array::from_fn(|index| {
        let value = colors
            .get(index)
            .and_then(|color| u32::from_str_radix(color.trim_start_matches('#'), 16).ok())
            .unwrap_or(FALLBACKS[index]);
        rgb(value).0
    })
}

fn beat_pulse(strength: f32, age_s: f32) -> f32 {
    (strength * (1.0 - age_s / 0.45).clamp(0.0, 1.0) * 2.5).clamp(0.0, 1.0)
}

fn tempo_speed(beat_period: f32) -> f32 {
    (0.5 / beat_period.clamp(0.25, 1.5)).clamp(0.65, 1.75)
}

fn motion_speed(beat_period: f32, beat: f32) -> f32 {
    tempo_speed(beat_period) * (1.0 + beat.clamp(0.0, 1.0) * 2.6)
}

fn glow_bounds(width: f32, height: f32, position: &str, width_px: f32) -> ([f32; 4], f32) {
    let inset = width_px.max(3.0);
    let edge_width = inset.max(8.0);
    let (x, y, width, height, corner) = match position {
        "left" => (0.0, 0.0, edge_width, height, 0.0),
        "right" => (width - edge_width, 0.0, edge_width, height, 0.0),
        _ => (0.0, 0.0, width, height, 0.0),
    };
    ([x, y, width, height], corner)
}

impl GlowFx {
    fn with_state(shared: Arc<Mutex<OverlayData>>) -> Self {
        Self {
            renderer: None,
            shared: Some(shared),
            logged_first_frame: false,
            motion_time: 0.0,
            last_frame_at: None,
        }
    }
}

impl Compositor<State> for GlowFx {
    fn animating(&self) -> bool {
        true
    }

    fn render(&mut self, frame: &mut Frame<'_, State>) {
        frame.draw_ui();
        let data = self
            .shared
            .as_ref()
            .expect("overlay state")
            .lock()
            .unwrap()
            .clone();
        if !self.logged_first_frame {
            println!(
                "[RuneOverlay] First compositor frame: target={}x{} glow_enabled={} position={} intensity={:.2}",
                frame.size.0, frame.size.1, data.glow_enabled, data.position, data.intensity
            );
            self.logged_first_frame = true;
        }
        let device_key = frame.device_key();
        if self
            .renderer
            .as_ref()
            .is_none_or(|(key, format, _)| *key != device_key || *format != frame.format)
        {
            self.renderer = Some((
                device_key,
                frame.format,
                PlasmaRimRenderer::new(frame.device, frame.format),
            ));
        }
        let (_, _, renderer) = self.renderer.as_ref().expect("renderer was initialized");

        let scale = frame.rt.env.scale;
        let width = frame.size.0 as f32 / scale;
        let height = frame.size.1 as f32 / scale;
        let ([edge_x, edge_y, edge_width, edge_height], corner) =
            glow_bounds(width, height, &data.position, data.width_px);
        let beat_age = data.beat_at.elapsed().as_secs_f32();
        let beat = beat_pulse(data.beat_strength, beat_age);
        let now = Instant::now();
        if let Some(previous) = self.last_frame_at.replace(now) {
            let dt = now.duration_since(previous).as_secs_f32().clamp(0.0, 0.1);
            self.motion_time += dt * motion_speed(data.beat_period, beat);
        }
        let time = self.motion_time;
        let colors = parse_palette(&data.colors);
        if data.glow_enabled {
            let bounds = [
                edge_x * scale,
                edge_y * scale,
                edge_width * scale,
                edge_height * scale,
            ];
            renderer.render(
                frame.queue,
                frame.encoder,
                frame.target,
                plasma_rim_uniforms(
                    [frame.size.0 as f32, frame.size.1 as f32],
                    bounds,
                    corner * scale,
                    time,
                    time * 0.025,
                    beat,
                    (data.width_px / 8.0).clamp(1.0, 4.0) * 1.15,
                    data.intensity,
                    colors,
                ),
            );
        }
    }
}

fn main() {
    let shared = Arc::new(Mutex::new(OverlayData::default()));
    let revision = Arc::new(AtomicU64::new(0));
    let quit = Arc::new(AtomicBool::new(false));
    let _ = GLOBALS.set((shared.clone(), revision.clone(), quit.clone()));
    let (reader_shared, reader_revision, reader_quit) =
        (shared.clone(), revision.clone(), quit.clone());
    std::thread::spawn(move || {
        for line in BufReader::new(std::io::stdin())
            .lines()
            .map_while(Result::ok)
        {
            let Ok(message) = serde_json::from_str::<Value>(&line) else {
                continue;
            };
            let is_quit = message.get("type").and_then(Value::as_str) == Some("quit");
            if is_quit {
                reader_quit.store(true, Ordering::Release);
                reader_revision.fetch_add(1, Ordering::Release);
                break;
            }
            if apply_message(&mut reader_shared.lock().unwrap(), &message) {
                reader_revision.fetch_add(1, Ordering::Release);
            }
        }
    });

    rune::run_windows(move |displays| {
        displays
            .iter()
            .enumerate()
            .map(|(index, display)| {
                WindowSpec::from_app(
                    format!("rune-glow-{index}"),
                    App::new(AppSpec {
                        poll: Some(poll),
                        ..AppSpec::new("Rune Lyric Glow", (800.0, 600.0), State::new, view)
                    })
                    .compositor(GlowFx::with_state(shared.clone())),
                )
                .options(WindowOptions::overlay(display))
            })
            .collect::<Vec<_>>()
    });
}

#[cfg(test)]
mod tests {
    use super::{
        OverlayData, apply_message, beat_pulse, glow_bounds, motion_speed, plasma_rim_uniforms,
        tempo_speed,
    };
    use serde_json::json;

    #[test]
    fn settings_message_applies_the_selected_lyric_transition() {
        let mut data = OverlayData::default();
        assert!(apply_message(
            &mut data,
            &json!({"type": "settings", "lyric_transition": "fisheye"})
        ));
        assert_eq!(data.lyric_transition, "fisheye");
    }

    #[test]
    fn lyric_message_updates_the_active_word_index() {
        let mut data = OverlayData::default();
        assert!(apply_message(
            &mut data,
            &json!({
                "type": "lyric",
                "current": "one two three",
                "next": "next line",
                "active_word": 2
            })
        ));
        assert_eq!(data.current, "one two three");
        assert_eq!(data.active_word, 2);
    }

    #[test]
    fn both_edge_glow_reaches_screen_bounds_without_an_inset_gap() {
        let (bounds, _) = glow_bounds(1920.0, 1080.0, "both", 18.0);
        assert_eq!(bounds, [0.0, 0.0, 1920.0, 1080.0]);
    }

    #[test]
    fn plasma_rim_uniforms_keep_opacity_in_shader_detail_slot() {
        let values = plasma_rim_uniforms(
            [1920.0, 1080.0],
            [8.0, 8.0, 1904.0, 1064.0],
            12.0,
            4.0,
            0.2,
            0.0,
            1.15,
            0.6,
            [
                [1.0, 0.0, 0.0],
                [0.0, 1.0, 0.0],
                [0.0, 0.0, 1.0],
                [1.0, 1.0, 0.0],
                [1.0, 0.0, 1.0],
            ],
        );
        assert_eq!(values.len(), 36);
        assert_eq!(&values[4..8], &[1904.0, 1064.0, 12.0, 0.0]);
        assert_eq!(&values[8..12], &[4.0, 0.2, 0.5, 0.55]);
        assert_eq!(&values[12..16], &[1.15, 0.6, 0.0, 0.0]);
        assert_eq!(&values[16..20], &[1.0, 0.0, 0.0, 1.0]);
        assert_eq!(&values[32..36], &[1.0, 0.0, 1.0, 1.0]);
    }

    #[test]
    fn ported_plasma_rim_shader_validates() {
        let module = naga::front::wgsl::parse_str(include_str!("plasma_rim.wgsl"))
            .expect("ported plasmaRim WGSL should parse");
        naga::valid::Validator::new(
            naga::valid::ValidationFlags::all(),
            naga::valid::Capabilities::all(),
        )
        .validate(&module)
        .expect("ported plasmaRim WGSL should validate");
    }

    #[test]
    fn beat_pulse_boosts_real_detector_strength_for_a_short_visual_hit() {
        assert!((beat_pulse(0.24, 0.0) - 0.6).abs() < 0.001);
        assert!(beat_pulse(0.24, 0.225) > 0.29);
        assert_eq!(beat_pulse(0.24, 0.45), 0.0);
    }

    #[test]
    fn glow_motion_tracks_tempo_and_accelerates_on_each_beat() {
        assert!(tempo_speed(0.3) > tempo_speed(0.9));
        assert!((tempo_speed(0.5) - 1.0).abs() < 0.001);
        assert!(motion_speed(0.5, 1.0) > motion_speed(0.5, 0.0));
        assert!((motion_speed(0.5, 1.0) - 3.6).abs() < 0.001);
    }

    #[test]
    fn plasma_rim_pipeline_writes_visible_pixels_offscreen() {
        use rune::render::{Gpu, OFFSCREEN_FORMAT, Offscreen};

        let gpu = Gpu::headless();
        let renderer = super::PlasmaRimRenderer::new(&gpu.device, OFFSCREEN_FORMAT);
        let render = |beat| {
            let target = Offscreen::new(&gpu.device, 64, 64);
            let mut encoder = gpu
                .device
                .create_command_encoder(&wgpu::CommandEncoderDescriptor::default());
            {
                let _clear = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                    label: Some("clear plasma rim test target"),
                    color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                        view: &target.view,
                        depth_slice: None,
                        resolve_target: None,
                        ops: wgpu::Operations {
                            load: wgpu::LoadOp::Clear(wgpu::Color::TRANSPARENT),
                            store: wgpu::StoreOp::Store,
                        },
                    })],
                    depth_stencil_attachment: None,
                    timestamp_writes: None,
                    occlusion_query_set: None,
                    multiview_mask: None,
                });
            }
            renderer.render(
                &gpu.queue,
                &mut encoder,
                &target.view,
                super::plasma_rim_uniforms(
                    [64.0, 64.0],
                    [4.0, 4.0, 56.0, 56.0],
                    12.0,
                    1.25,
                    0.2,
                    beat,
                    1.8,
                    0.6,
                    [
                        [1.0, 0.08, 0.02],
                        [0.05, 0.1, 1.0],
                        [0.1, 1.0, 0.2],
                        [1.0, 0.8, 0.1],
                        [0.8, 0.1, 1.0],
                    ],
                ),
            );
            target.copy(&mut encoder);
            gpu.queue.submit([encoder.finish()]);
            target.read(&gpu.device)
        };

        let calm_pixels = render(0.0);
        let pulse_pixels = render(1.0);
        let visible = pulse_pixels
            .chunks_exact(4)
            .filter(|pixel| pixel[3] > 0 && (pixel[0] > 0 || pixel[1] > 0 || pixel[2] > 0))
            .count();
        let alpha_sum = |pixels: &[u8]| -> u64 {
            pixels
                .chunks_exact(4)
                .map(|pixel| u64::from(pixel[3]))
                .sum()
        };
        assert!(
            visible > 0,
            "plasma rim pipeline produced no visible pixels"
        );
        assert!(
            alpha_sum(&pulse_pixels) > alpha_sum(&calm_pixels),
            "beat pulse should increase the rendered glow alpha"
        );
    }
}
