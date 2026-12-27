// Draws the water away from the page, so the graphics driver never holds up a scroll or a tap.

const CORNERS = "attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}";

// Light on shallow water: three folded waves, and rings where something touched the surface.
const LIGHT = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform vec2 size; uniform float t; uniform vec3 lo, mid, hi; uniform vec3 drops[5];
void main(){
  vec2 p = gl_FragCoord.xy / size.y;
  float ring = 0.;
  for (int i = 0; i < 5; i++) {
    float gone = drops[i].z;
    float d = distance(p, drops[i].xy) - gone * .24;
    ring += sin(d * 85.) * exp(-abs(d) * 24.) * exp(-gone * .9) * step(0., gone);
  }
  vec2 q = p * 4.2 + ring * .22;
  float net = 0.;
  for (int i = 0; i < 3; i++) {
    float k = float(i);
    q += .62 * vec2(sin(q.y * 1.4 + t * .42 + k * 1.9), cos(q.x * 1.2 - t * .34 + k * 2.6));
    net += pow(1. - abs(sin(q.x * .9 + q.y * .7 + k)), 6.);
  }
  net /= 3.;
  float deep = .5 + .5 * sin(p.x * 1.7 - p.y * 1.3 + t * .09);
  vec3 c = mix(lo, mid, smoothstep(0., .6, deep * .7 + net));
  c = mix(c, hi, clamp(smoothstep(.16, .85, net) * .85 + ring * .4, 0., 1.));
  gl_FragColor = vec4(c, 1.);
}`;

const DROPS = 5;
const TINTS = ["lo", "mid", "hi"] as const;

export type WaterMessage = {
  canvas?: OffscreenCanvas;
  size?: [width: number, height: number];
  tints?: Record<(typeof TINTS)[number], [number, number, number]>;
  moving?: boolean;
  /** A touch, from the left and from the bottom, in heights of the water. */
  drop?: [x: number, y: number];
};

let gl: WebGLRenderingContext | null = null;
let program: WebGLProgram;
let moving = false;
let ready = false;
let frame = 0;
let last = 0;
let own = 0;
let next = 0;
const drops = new Float32Array(DROPS * 3).fill(-1);
const born = new Array<number>(DROPS).fill(-Infinity);
const at = (name: string) => gl!.getUniformLocation(program, name);

function start(canvas: OffscreenCanvas) {
  const found = canvas.getContext("webgl", {
    alpha: false,
    antialias: false,
    powerPreference: "low-power",
    failIfMajorPerformanceCaveat: true,
  });
  if (!found) return;
  program = found.createProgram();
  for (const [type, source] of [
    [found.VERTEX_SHADER, CORNERS],
    [found.FRAGMENT_SHADER, LIGHT],
  ] as const) {
    const shader = found.createShader(type)!;
    found.shaderSource(shader, source);
    found.compileShader(shader);
    found.attachShader(program, shader);
  }
  found.linkProgram(program);
  if (!found.getProgramParameter(program, found.LINK_STATUS)) return;
  gl = found;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const corner = gl.getAttribLocation(program, "a");
  gl.enableVertexAttribArray(corner);
  gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0);
}

function touch(x: number, y: number) {
  drops[next * 3] = x;
  drops[next * 3 + 1] = y;
  born[next] = performance.now();
  next = (next + 1) % DROPS;
}

function loop() {
  if (!gl) return;
  const now = performance.now();
  frame = moving ? requestAnimationFrame(loop) : 0;
  if (moving && now - last < 30) return; // Water does not need 60 pictures a second.
  last = now;
  if (moving && now - own > 5200) {
    own = now;
    touch((gl.canvas.width / gl.canvas.height) * (0.2 + Math.random() * 0.6), 0.4);
  }
  for (let i = 0; i < DROPS; i++) {
    const age = (now - born[i]) / 1000;
    drops[i * 3 + 2] = age < 6 ? age : -1;
  }
  gl.uniform1f(at("t"), 40 + now / 1000);
  gl.uniform3fv(at("drops"), drops);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
  if (!ready) self.postMessage("ready");
  ready = true;
}

self.onmessage = ({ data }: MessageEvent<WaterMessage>) => {
  if (data.canvas) start(data.canvas);
  if (!gl) return;
  if (data.size) {
    const [width, height] = data.size;
    gl.canvas.width = width;
    gl.canvas.height = height;
    gl.viewport(0, 0, width, height);
    gl.uniform2f(at("size"), width, height);
  }
  if (data.tints) for (const tint of TINTS) gl.uniform3fv(at(tint), data.tints[tint]);
  if (data.drop) touch(...data.drop);
  if (data.moving !== undefined) moving = data.moving;
  frame ||= requestAnimationFrame(loop);
};
