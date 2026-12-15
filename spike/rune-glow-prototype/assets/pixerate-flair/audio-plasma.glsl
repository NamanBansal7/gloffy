// Pixerate Flair 0.157.3: Audio plasma. MIT licensed reference source.
// Host uniforms iResolution, iTime, iAudio, iSpectrum[16], and iBeat are supplied by Flair.

// Audio plasma: layered sines warped by noise; the bass pushes the flow, the mids tilt the palette, the highs add grain.
uniform float uScale;        // @control min=0.5 max=6 default=2.4 label="Scale"
uniform float uFlow;         // @control min=0 max=2 default=0.5 label="Flow"
uniform float uReact;        // @control min=0 max=2 default=1 label="Reactivity"
uniform vec3 uPhase;         // @control color default=#1A66B3 label="Palette phase"
uniform float uContrast;     // @control min=0.5 max=2 default=1.1 label="Contrast"
uniform bool uDemo;         // @control default=true label="Demo when silent"

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}
vec2 hash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}

float vnoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  float a = hash12(i);
  float b = hash12(i + vec2(1.0, 0.0));
  float c = hash12(i + vec2(0.0, 1.0));
  float d = hash12(i + vec2(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

vec3 palette(float t, vec3 a, vec3 b, vec3 c, vec3 d) {
  return a + b * cos(6.28318 * (c * t + d));
}

bool soundDemo() { return uDemo && iBeat == 0.0 && dot(iAudio, iAudio) == 0.0; }
// The demo: a kick every half second, a hat between, and a gently wandering pink-ish spectrum.
float demoKick() { return exp(-mod(iTime, 0.5) * 7.0); }
float demoHat() { return exp(-mod(iTime + 0.25, 0.5) * 16.0); }
vec4 sound() {
  if (!soundDemo()) return iAudio;
  float k = demoKick();
  float mid = 0.4 + 0.12 * sin(iTime * 1.7) + 0.1 * sin(iTime * 3.1);
  return vec4(0.45 + 0.3 * k + 0.1 * mid, 0.3 + 0.65 * k, mid, 0.25 + 0.4 * demoHat() + 0.08 * sin(iTime * 5.3));
}
float beat() { return soundDemo() ? mod(iTime, 0.5) : iBeat; }
float spectrum(float x) {
  x = clamp(x, 0.0, 1.0);
  if (soundDemo()) {
    float tilt = 0.8 - 0.5 * x;
    float wander = 0.6 + 0.25 * sin(iTime * 0.7 + x * 5.0) + 0.1 * sin(x * 23.0 + iTime * 2.3) + 0.07 * sin(x * 47.0 - iTime * 3.7);
    return clamp(tilt * wander + 0.55 * demoKick() * exp(-x * 7.0) + 0.35 * demoHat() * smoothstep(0.55, 0.9, x), 0.0, 1.0);
  }
  float f = x * 63.0;
  int i = int(f);
  int j = min(i + 1, 63);
  return mix(iSpectrum[i / 4][i % 4], iSpectrum[j / 4][j % 4], f - float(i));
}

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
  vec2 p = (fragCoord - 0.5 * iResolution.xy) / iResolution.y;
  vec4 s = sound() * uReact;
  float b = beat();
  float hit = b >= 0.0 ? exp(-b * 5.0) * uReact : 0.0;
  float t = iTime * uFlow;
  // The bass pushes the pattern on (a nudge that settles back, not a jump in time).
  float push = 0.8 * s.y + 0.5 * hit;
  vec2 q = p * uScale * (1.0 - 0.1 * s.y);
  vec2 w = vec2(vnoise(q * 0.7 + t * 0.3), vnoise(q * 0.7 - t * 0.27 + 5.0)) - 0.5;
  q += w * (1.2 + 1.5 * s.z);
  float v = sin(q.x + t + push);
  v += sin(q.y * 1.3 - t * 0.8 + push * 0.7);
  v += sin((q.x + q.y) * 0.8 + t * 0.6);
  v += sin(length(q + vec2(sin(t * 0.4), cos(t * 0.3))) * 2.0 - t * 1.2 - push * 1.5);
  v = v * 0.25 * uContrast;
  // The mids turn the palette; the highs add a fine shimmer.
  vec3 col = palette(v * 0.7 + 0.15 * s.z + 0.05 * t, vec3(0.45, 0.4, 0.5), vec3(0.4, 0.35, 0.4), vec3(0.8, 0.7, 0.6), uPhase + vec3(0.0, 0.1 * s.w, 0.2 * s.y));
  col *= 0.75 + 0.35 * s.x + 0.4 * hit;
  col += (hash12(fragCoord + floor(iTime * 30.0)) - 0.5) * 0.06 * s.w;
  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
