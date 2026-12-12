"use client";

import { useEffect, useRef } from "react";

const vertexSource = `#version 300 es
in vec2 aPosition;
out vec2 vUv;

void main() {
  vUv = aPosition * 0.5 + 0.5;
  gl_Position = vec4(aPosition, 0.0, 1.0);
}`;

const fragmentSource = `#version 300 es
precision highp float;
uniform float uTime;
in vec2 vUv;
out vec4 outColor;

vec3 permute(vec3 x) { return mod(((x * 34.0) + 1.0) * x, 289.0); }

float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
  vec2 i = floor(v + dot(v, C.yy));
  vec2 x0 = v - i + dot(i, C.xx);
  vec2 i1 = x0.x > x0.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod(i, 289.0);
  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
  vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
  m = m * m;
  m = m * m;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 a0 = x - floor(x + 0.5);
  m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
  vec3 g;
  g.x = a0.x * x0.x + h.x * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}

float bayerDither4x4(vec2 coord) {
  const int matrix[16] = int[16](0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5);
  ivec2 texel = ivec2(mod(coord, 4.0));
  return float(matrix[texel.y * 4 + texel.x]) / 16.0;
}

void main() {
  float noise = snoise(vUv * 2.4 + vec2(uTime * 0.055, uTime * 0.026)) * 0.19;
  float diagonal = mix(vUv.x, 1.0 - vUv.y, 0.42);
  float bands = floor(clamp((diagonal + noise) * 8.0 + bayerDither4x4(gl_FragCoord.xy), 0.0, 8.0)) / 8.0;
  vec3 night = vec3(0.088, 0.055, 0.135);
  vec3 violet = vec3(0.40, 0.27, 0.64);
  float vignette = smoothstep(0.15, 0.72, distance(vUv, vec2(0.56, 0.54)));
  vec3 color = mix(night, violet, bands * (1.0 - vignette * 0.7));
  outColor = vec4(color, 1.0);
}`;

function compile(gl, type, source) {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return shader;
  gl.deleteShader(shader);
  return null;
}

function prepare(gl) {
  const vertex = compile(gl, gl.VERTEX_SHADER, vertexSource);
  const fragment = compile(gl, gl.FRAGMENT_SHADER, fragmentSource);
  const program = gl.createProgram();
  if (program && vertex && fragment) {
    gl.attachShader(program, vertex);
    gl.attachShader(program, fragment);
    gl.linkProgram(program);
  }
  if (vertex) gl.deleteShader(vertex);
  if (fragment) gl.deleteShader(fragment);
  if (!program || !gl.getProgramParameter(program, gl.LINK_STATUS)) {
    if (program) gl.deleteProgram(program);
    return null;
  }

  const geometry = gl.createBuffer();
  if (!geometry) {
    gl.deleteProgram(program);
    return null;
  }
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, geometry);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "aPosition");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  return { program, geometry, time: gl.getUniformLocation(program, "uTime") };
}

export default function HeroGeometric({ className, animate = true }) {
  const surface = useRef(null);

  useEffect(() => {
    if (!animate || !window.matchMedia("(min-width: 760px)").matches) return;
    const canvas = surface.current;
    const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "low-power" });
    if (!gl) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let scene = prepare(gl);
    let visible = false;
    let handle = 0;
    let lastFrame = 0;

    function render(seconds) {
      if (!scene || gl.isContextLost()) return;
      gl.uniform1f(scene.time, seconds);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      canvas.dataset.active = "true";
    }

    function resize() {
      const { width, height } = canvas.getBoundingClientRect();
      const ratio = Math.min(1, 560 / Math.max(width, 1));
      canvas.width = Math.max(1, Math.round(width * ratio));
      canvas.height = Math.max(1, Math.round(height * ratio));
      gl.viewport(0, 0, canvas.width, canvas.height);
      render(reducedMotion.matches ? 0 : lastFrame / 1000);
    }

    function loop(time) {
      if (time - lastFrame >= 40) {
        lastFrame = time;
        render(time / 1000);
      }
      handle = requestAnimationFrame(loop);
    }

    function sync() {
      cancelAnimationFrame(handle);
      if (scene && visible && !document.hidden && !reducedMotion.matches) handle = requestAnimationFrame(loop);
      else if (reducedMotion.matches) render(0);
    }

    function lose(event) {
      event.preventDefault();
      scene = null;
      delete canvas.dataset.active;
      sync();
    }

    function restore() {
      scene = prepare(gl);
      resize();
      sync();
    }

    const visibility = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; sync(); });
    const dimensions = new ResizeObserver(resize);
    visibility.observe(canvas);
    dimensions.observe(canvas);
    reducedMotion.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    canvas.addEventListener("webglcontextlost", lose);
    canvas.addEventListener("webglcontextrestored", restore);

    return () => {
      cancelAnimationFrame(handle);
      visibility.disconnect();
      dimensions.disconnect();
      reducedMotion.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
      canvas.removeEventListener("webglcontextlost", lose);
      canvas.removeEventListener("webglcontextrestored", restore);
      delete canvas.dataset.active;
      if (scene) {
        gl.deleteBuffer(scene.geometry);
        gl.deleteProgram(scene.program);
      }
    };
  }, [animate]);

  return <canvas aria-hidden="true" ref={surface} className={className} />;
}
