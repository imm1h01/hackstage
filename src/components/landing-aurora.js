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
uniform float uAspect;
in vec2 vUv;
out vec4 outColor;

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(41.93, 289.17))) * 43758.5453);
}

float noise(vec2 p) {
  vec2 cell = floor(p);
  vec2 f = fract(p);
  vec2 blend = f * f * (3.0 - 2.0 * f);
  float bottom = mix(hash(cell), hash(cell + vec2(1.0, 0.0)), blend.x);
  float top = mix(hash(cell + vec2(0.0, 1.0)), hash(cell + vec2(1.0)), blend.x);
  return mix(bottom, top, blend.y);
}

float ribbon(vec2 p, float phase, float width, float feather) {
  float fold = p.y + sin(p.x * 2.0 + phase) * 0.21;
  fold += sin(p.x * 4.4 - phase * 0.7) * 0.046;
  return 1.0 - smoothstep(width, width + feather, abs(fold));
}

void main() {
  float time = uTime * 0.24;
  vec2 p = (vUv - 0.5) * vec2(uAspect, 1.0);
  p.y -= p.x * 0.18;
  float drift = noise(p * 2.5 + vec2(time * 0.4, -time * 0.22));
  p += vec2(drift * 0.10, drift * 0.13);

  float violet = ribbon(p + vec2(0.0, -0.13), time, 0.016, 0.19);
  float mint = ribbon(p * vec2(0.86, 1.22) + vec2(0.1, 0.08), -time * 1.2 + 1.2, 0.008, 0.13);
  float pearl = ribbon(p + vec2(-0.2, 0.20), time * 0.75 - 1.1, 0.01, 0.14);
  float sheen = pow(max(0.0, sin(p.y * 22.0 + drift * 3.2 - time)), 4.0);
  vec3 shade = vec3(0.048, 0.043, 0.064);
  vec3 color = shade + violet * vec3(0.30, 0.18, 0.48);
  color += mint * vec3(0.06, 0.23, 0.21);
  color += pearl * vec3(0.21, 0.13, 0.17);
  color += sheen * (violet + mint) * vec3(0.055, 0.064, 0.084);
  color += (hash(gl_FragCoord.xy) - 0.5) * 0.035;
  outColor = vec4(color, 1.0);
}
`;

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
  return {
    program, geometry,
    time: gl.getUniformLocation(program, "uTime"),
    aspect: gl.getUniformLocation(program, "uAspect"),
  };
}

export default function SilkAurora({ className, animate }) {
  const surface = useRef(null);

  useEffect(() => {
    if (!animate || !window.matchMedia("(min-width: 760px)").matches) return;
    const canvas = surface.current;
    const gl = canvas.getContext("webgl2", { antialias: false, alpha: true, powerPreference: "low-power", failIfMajorPerformanceCaveat: true });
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
      const ratio = Math.min(1, 720 / Math.max(width, 1));
      canvas.width = Math.max(1, Math.round(width * ratio));
      canvas.height = Math.max(1, Math.round(height * ratio));
      gl.viewport(0, 0, canvas.width, canvas.height);
      if (scene) gl.uniform1f(scene.aspect, Math.min(2.5, width / Math.max(height, 1)));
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
