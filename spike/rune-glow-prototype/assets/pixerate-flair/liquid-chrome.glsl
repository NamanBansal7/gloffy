// Pixerate Flair 0.157.3: Liquid chrome. MIT licensed reference source.
// Host uniforms iResolution, iTime, iAudio, iSpectrum[16], and iBeat are supplied by Flair.

// Liquid chrome: a height field (a cone, pumped by the bass, rippled by the spectrum) shaded as a mirror reflecting a studio.
uniform float uPump;         // @control min=0 max=2 default=1 label="Bass pump"
uniform float uRipple;       // @control min=0 max=2 default=1 label="Ripples"
uniform float uSplash;       // @control min=0 max=2 default=1 label="Beat splash"
uniform vec3 uTint;          // @control color default=#E6EBF5 label="Metal tint"
uniform vec3 uLightA;        // @control color default=#FF4FD8 label="Light 1"
uniform vec3 uLightB;        // @control color default=#38BDF8 label="Light 2"
uniform vec3 uBackground;    // @control color default=#08080C label="Background"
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

// The cone's radius, in frame heights.
const float R = 0.42;

// The surface's height at c (from the centre), all of it in frame heights.
float height(vec2 c, vec4 s, float b, float hit) {
  float r = length(c) / R;
  // A shallow dish with a domed dust cap.
  float h = -0.12 * (1.0 - r) + 0.05 * exp(-r * r / 0.05);
  // The bass pushes the middle in and out, with a quick wobble after each kick.
  float pump = (s.y - 0.45) * 0.09 * uPump + hit * 0.04 * uSplash * cos(b * 38.0);
  h += pump * (1.0 - smoothstep(0.0, 1.0, r));
  // Rings running outward, one to a band of the spectrum, and an angular shiver for the highs.
  for (int i = 0; i < 6; i++) {
    float x = (float(i) + 0.5) / 6.0;
    h += uRipple * 0.008 * spectrum(x) * sin(r * (14.0 + 22.0 * x) - iTime * (5.0 + 6.0 * x) + float(i) * 1.7) * (0.4 + r);
  }
  h += uRipple * 0.004 * s.w * sin(atan(c.y, c.x) * 7.0 + iTime * 3.0) * sin(r * 30.0 - iTime * 9.0) * r;
  // The splash: a ring wave out from the middle on each beat.
  if (b >= 0.0) h += uSplash * 0.03 * exp(-b * 3.0) * exp(-pow((r - b * 2.2) / 0.06, 2.0));
  return h;
}

// A dark studio: a big softbox above, two coloured strip lights, a glow off the floor.
vec3 studio(vec3 d) {
  vec3 c = uBackground * 0.6 + vec3(0.06) * (d.y * 0.5 + 0.5);
  c += vec3(1.8) * smoothstep(0.32, 0.2, abs(d.x + 0.1)) * smoothstep(0.12, 0.3, d.y);
  c += uLightA * 1.8 * smoothstep(0.1, 0.03, abs(d.x - 0.42 + 0.15 * d.y));
  c += uLightB * 1.8 * smoothstep(0.1, 0.03, abs(d.x + 0.45 - 0.1 * d.y)) * smoothstep(-0.7, 0.1, d.y);
  c += mix(uLightA, uLightB, 0.5) * 0.45 * smoothstep(-0.1, -0.5, d.y);
  return c;
}

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
  float px = 1.0 / iResolution.y;
  vec2 c = (fragCoord - 0.5 * iResolution.xy) * px;
  vec4 s = sound();
  float b = beat();
  float hit = b >= 0.0 ? exp(-b * 5.0) : 0.0;
  float r = length(c) / R;
  // A view ray with a little perspective, so even the flat middle shows the room.
  vec3 view = normalize(vec3(c * 1.4, -1.0));
  vec3 col = uBackground * (1.0 - 0.5 * length(c));
  col *= 1.0 - 0.7 * exp(-max(r - 1.12, 0.0) * 8.0);
  if (r < 1.12) {
    vec3 n;
    vec3 tint;
    if (r < 1.0) {
      // The cone: its normal from the height field's slope, and a mirror for a surface.
      float e = 2.0 * px;
      float h = height(c, s, b, hit);
      n = normalize(vec3(-(height(c + vec2(e, 0.0), s, b, hit) - h) / e, -(height(c + vec2(0.0, e), s, b, hit) - h) / e, 1.0));
      tint = uTint;
    } else {
      // The rubber surround: a half-round roll, dark and dull.
      float x = (r - 1.06) / 0.06;
      n = normalize(vec3(normalize(c) * x, sqrt(max(1.0 - x * x, 0.0)) + 0.05));
      tint = vec3(0.12);
    }
    vec3 ref = reflect(view, n);
    float fresnel = pow(1.0 - max(dot(-view, n), 0.0), 5.0);
    vec3 surface = studio(ref) * tint * (0.65 + 0.35 * fresnel);
    col = mix(col, surface, clamp((1.12 - r) * R / px, 0.0, 1.0));
  }
  // Drops thrown off by the splash: out, up towards us (growing), and back.
  if (b >= 0.0 && b < 0.7 && uSplash > 0.0) {
    float seed = floor((iTime - b) * 8.0);
    float up = 4.0 * b * (0.7 - b) / 0.49;
    for (int i = 0; i < 10; i++) {
      vec2 hh = hash22(vec2(float(i) * 3.1, seed));
      float ang = 6.28318 * (float(i) + hh.x) / 10.0;
      vec2 at = vec2(cos(ang), sin(ang)) * (R * (0.3 + 0.2 * hh.y) + (0.25 + 0.35 * hh.y) * b * uSplash * (0.6 + s.y));
      float rad = (0.006 + 0.008 * hh.y) * (1.0 + 1.5 * up) * min(uSplash, 1.0);
      vec2 q = (c - at) / rad;
      float qq = dot(q, q);
      if (qq < 1.0) {
        vec3 dn = vec3(q, sqrt(1.0 - qq));
        col = mix(col, studio(reflect(view, dn)) * uTint, clamp((1.0 - sqrt(qq)) * rad / px, 0.0, 1.0));
      }
    }
  }
  fragColor = vec4(col, 1.0);
}
