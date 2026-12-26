// The 3D landing page: one sheet of paper with the headline lying on it as thin
// letters. Fine lines are engraved across the sheet, as on a banknote. A wave
// runs through the sheet where the visitor points, taps, types or scrolls: the
// lines bend and crowd as it passes, and the letters float on it.
//
// One unit of the scene is one CSS pixel, so the letters sit exactly where the
// page puts them. landing.js hands over three.js as THREE and calls frame().
import { CAP_HEIGHT, LETTERS, UNITS_PER_EM } from "./wall-letters.js";
import { clamp } from "./util.js";

/** The closed shapes of one letter, from its SVG path (M L H V Q Z). */
function letterShapes(THREE, path) {
  const pen = new THREE.ShapePath();
  const tokens = path.match(/[A-Z]|-?\d+/g);
  let x = 0;
  let y = 0;
  let at = 0;
  let command = "";
  const next = () => Number(tokens[at++]);
  while (at < tokens.length) {
    if (/[A-Z]/.test(tokens[at])) command = tokens[at++];
    if (command === "M") { x = next(); y = next(); pen.moveTo(x, y); }
    else if (command === "L") { x = next(); y = next(); pen.lineTo(x, y); }
    else if (command === "H") { x = next(); pen.lineTo(x, y); }
    else if (command === "V") { y = next(); pen.lineTo(x, y); }
    else if (command === "Q") {
      const controlX = next();
      const controlY = next();
      x = next();
      y = next();
      pen.quadraticCurveTo(controlX, controlY, x, y);
    }
  }
  return pen.toShapes();
}

// ===== Light =====
// A flat sheet must come out in exactly the page's colour, so that it joins
// the rest of the page. So the cool light from everywhere plus the one lamp add
// up to 1 on paper that faces the visitor.
const LAMP_FACING = 0.88; // how squarely the lamp meets flat paper (a cosine)
const LAMP_SIDEWAYS = 0.475;
const LAMP_DISTANCE = 2400;
const AMBIENT = [0.46, 0.5, 0.63];

function createLights(THREE) {
  const ambient = new THREE.AmbientLight(new THREE.Color().setRGB(...AMBIENT), Math.PI);
  const lamp = new THREE.DirectionalLight(
    new THREE.Color().setRGB(...AMBIENT.map((part) => (1 - part) / LAMP_FACING)),
    Math.PI
  );
  lamp.castShadow = true;
  lamp.shadow.bias = -0.0005;
  lamp.shadow.normalBias = 1.5;
  lamp.shadow.mapSize.set(2048, 2048);
  lamp.shadow.intensity = 0.45;
  return { ambient, lamp };
}

// ===== The engraving =====
// The paper's shader draws the lines. Each one is pushed up by the height of the
// sheet under it, so a wave shows as lines that bend and crowd; relief() gives
// them their shape at rest. A line that carries a wave grows a little heavier
// and turns to the accent colour.
const ENGRAVING_HEAD = `
varying vec3 vSheet;
uniform vec3 uInk, uAccent;
uniform float uPitch, uLineWidth, uReliefSize, uTop;
uniform vec2 uFlow;
float relief(vec2 p) {
  vec2 q = p / uReliefSize;
  float a = sin(q.x * 1.6 + 0.9 * sin(q.y * 1.2 + 0.7 + uFlow.y * 0.6) + 0.3 + uFlow.x);
  float b = sin(q.y * 3.4 + 1.7 * sin(q.x * 1.3 + 1.1 + uFlow.x * 0.8) + 0.8 * a + uFlow.y * 1.5);
  float c = sin(q.x * 2.7 - q.y * 2.1 + 4.2 + uFlow.x - uFlow.y);
  return uReliefSize * (0.14 * a + 0.12 * b + 0.03 * c);
}`;

const ENGRAVING_COLOUR = `
{
  float height = vSheet.z;
  float line = (vSheet.y - 2.0 * height - relief(vSheet.xy)) / uPitch;
  float perPixel = max(length(vec2(dFdx(line), dFdy(line))), 1e-5);
  float wave = clamp(abs(height) * 0.085, 0.0, 1.0);
  // Every line keeps one width, however the lines crowd. Lines too close to
  // draw one by one become an even tone.
  float halfWidth = uLineWidth * (1.0 + wave * 0.6) * 0.5;
  float cover = clamp(halfWidth - abs(fract(line) - 0.5) / perPixel + 0.5, 0.0, 1.0);
  cover = mix(cover, min(1.0, 2.0 * halfWidth * perPixel), smoothstep(0.3, 0.55, perPixel));
  float strength = cover * 0.36 * (1.0 + wave * 1.25) * smoothstep(0.0, 14.0, uTop - vSheet.y);
  diffuseColor.rgb = mix(diffuseColor.rgb, mix(uInk, uAccent, wave), clamp(strength, 0.0, 1.0));
}`;

function createPaper(THREE, paperColour, uniforms) {
  const material = new THREE.MeshLambertMaterial({ color: paperColour });
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vSheet;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvSheet = position;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>${ENGRAVING_HEAD}`)
      .replace("#include <color_fragment>", `#include <color_fragment>${ENGRAVING_COLOUR}`);
  };
  return material;
}

// ===== The water =====
/** The sheet moves like still water: a grid of heights where each point is
 * pulled toward its four neighbours and loses a little each step. */
function createWater(cols, rows, cell) {
  let now = new Float32Array(cols * rows);
  let before = new Float32Array(cols * rows);
  const left = (-(cols - 1) * cell) / 2;
  const top = ((rows - 1) * cell) / 2;

  return {
    cols, rows, cell, left, top,
    heights: () => now,
    /** Press a round dent (or push a bump) into the sheet. */
    drop(x, y, strength, radius) {
      const size = radius / cell;
      const col = (x - left) / cell;
      const row = (top - y) / cell;
      const reach = Math.ceil(size * 2.5);
      for (let j = Math.max(1, Math.floor(row - reach)); j <= Math.min(rows - 2, Math.ceil(row + reach)); j++) {
        for (let i = Math.max(1, Math.floor(col - reach)); i <= Math.min(cols - 2, Math.ceil(col + reach)); i++) {
          now[j * cols + i] += strength * Math.exp(-((i - col) ** 2 + (j - row) ** 2) / size ** 2);
        }
      }
    },
    step() {
      for (let j = 1; j < rows - 1; j++) {
        for (let i = 1, k = j * cols + 1; i < cols - 1; i++, k++) {
          const pull = now[k - 1] + now[k + 1] + now[k - cols] + now[k + cols] - 4 * now[k];
          before[k] = (2 * now[k] - before[k] + 0.27 * pull) * 0.989;
        }
      }
      [now, before] = [before, now];
    },
  };
}

const LETTER_DEPTH = 0.03; // of the type size: thin, like card cut to shape
const STEEPNESS = 1.15; // how strongly the light shows a slope

export function createWall(THREE, { canvas, headline, letters, paper, ink, accent }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const paperColour = new THREE.Color(paper);
  const inkColour = new THREE.Color(ink);
  const scene = new THREE.Scene();
  scene.background = paperColour.clone();
  const camera = new THREE.PerspectiveCamera(34, 1, 10, 9000);
  // The lamp is part of the stage, so the sheet keeps its colour as it turns.
  const stage = new THREE.Group();
  const { ambient, lamp } = createLights(THREE);
  stage.add(lamp, lamp.target);
  scene.add(ambient, stage);

  const uniforms = {
    uInk: { value: inkColour.clone() },
    uAccent: { value: new THREE.Color(accent) },
    uPitch: { value: 7 },
    uLineWidth: { value: 0.8 },
    uReliefSize: { value: 400 },
    uTop: { value: 300 },
    uFlow: { value: new THREE.Vector2() },
  };
  const paperMaterial = createPaper(THREE, paperColour, uniforms);
  const letterMaterials = [
    new THREE.MeshStandardMaterial({ color: inkColour, roughness: 0.62 }),
    new THREE.MeshStandardMaterial({ color: inkColour.clone().multiplyScalar(0.8), roughness: 0.7 }),
  ];

  // Each letter turns about its own middle, and floats with a little weight:
  // it lags behind the sheet, then settles.
  const shapes = {};
  const floats = letters.map((element) => {
    const { path, width } = LETTERS[element.textContent];
    if (!shapes[element.textContent]) {
      const geometry = new THREE.ExtrudeGeometry(letterShapes(THREE, path), {
        depth: LETTER_DEPTH * UNITS_PER_EM,
        bevelEnabled: false,
        curveSegments: 9,
      });
      geometry.translate(-width / 2, -CAP_HEIGHT / 2, 0).computeBoundingBox();
      shapes[element.textContent] = geometry;
    }
    const mesh = new THREE.Mesh(shapes[element.textContent], letterMaterials);
    mesh.castShadow = mesh.receiveShadow = true;
    stage.add(mesh);
    return {
      element, mesh, width, x: 0, y: 0,
      height: { value: 0, speed: 0 },
      tipX: { value: 0, speed: 0 },
      tipY: { value: 0, speed: 0 },
    };
  });

  // ===== Size and place =====
  let width = 1;
  let height = 1;
  let typeSize = 100;
  let reach = 1; // waves are smaller where the type is smaller
  let water = null;
  let surface = null; // the height of each point as drawn
  let sheet = null;

  function buildSheet() {
    const cell = clamp(Math.round(width / 80), 9, 16);
    const cols = Math.ceil((width * 1.3) / cell) + 2;
    const rows = Math.ceil((height * 1.3) / cell) + 2;
    if (water?.cols === cols && water.rows === rows && water.cell === cell) return;
    water = createWater(cols, rows, cell);
    surface = new Float32Array(cols * rows);
    if (sheet) {
      stage.remove(sheet);
      sheet.geometry.dispose();
    }
    const geometry = new THREE.PlaneGeometry((cols - 1) * cell, (rows - 1) * cell, cols - 1, rows - 1);
    geometry.attributes.position.setUsage(THREE.DynamicDrawUsage);
    geometry.attributes.normal.setUsage(THREE.DynamicDrawUsage);
    sheet = new THREE.Mesh(geometry, paperMaterial);
    sheet.receiveShadow = true;
    sheet.frustumCulled = false;
    stage.add(sheet);
  }

  /** The bottom line of the type: an empty box at the end of it sits there. */
  function baseline() {
    const probe = document.createElement("i");
    probe.style.cssText = "display:inline-block;width:0;height:0";
    letters.at(-1).append(probe);
    const { bottom } = probe.getBoundingClientRect();
    probe.remove();
    return bottom;
  }

  /** Take every size and place from the page: the canvas, and each letter. */
  function layout() {
    const box = canvas.getBoundingClientRect();
    if (!box.width || !box.height) return;
    width = box.width;
    height = box.height;
    typeSize = parseFloat(getComputedStyle(headline).fontSize);
    reach = clamp(typeSize / 120, 0.62, 1);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);
    const distance = height / 2 / Math.tan((camera.fov * Math.PI) / 360);
    camera.aspect = width / height;
    camera.position.set(0, 0, distance);
    camera.near = distance * 0.2;
    camera.far = distance * 3;
    camera.updateProjectionMatrix();
    buildSheet();

    // Finer lines on a phone, and never thinner than the screen can draw.
    uniforms.uPitch.value = clamp(width / 190, 5.2, 7);
    uniforms.uReliefSize.value = clamp(Math.max(width, height) * 0.5, 330, 760);
    uniforms.uLineWidth.value = Math.max(0.72 * renderer.getPixelRatio(), 1.05);
    uniforms.uTop.value = height / 2;

    const base = baseline();
    for (const float of floats) {
      const letterBox = float.element.getBoundingClientRect();
      float.x = letterBox.left + letterBox.width / 2 - box.left - width / 2;
      float.y = height / 2 - (base - box.top) + ((CAP_HEIGHT / 2) * typeSize) / UNITS_PER_EM;
    }

    // The shadow map only has to hold the words.
    const [first, last] = [floats[0], floats.at(-1)];
    lamp.target.position.set((first.x + last.x) / 2, first.y, 0);
    const half = (last.x - first.x) / 2 + typeSize * 1.4;
    Object.assign(lamp.shadow.camera, { left: -half, right: half, top: half, bottom: -half, near: 100, far: 6000 });
    lamp.shadow.camera.updateProjectionMatrix();
    wakeFor(3000);
  }

  // ===== What the visitor does =====
  const pointer = { x: 0, y: 0, sideways: 0, upward: 0, isOn: false, until: Infinity };
  const bulge = { x: 0, y: 0, size: 0 }; // the soft rise that follows the pointer
  let active = false;
  let awakeUntil = 0; // nothing moves after this, so nothing is drawn
  let lastScroll = window.scrollY;

  function wakeFor(milliseconds) {
    awakeUntil = Math.max(awakeUntil, performance.now() + milliseconds);
  }

  function drop(x, y, strength, radius) {
    if (!water) return;
    water.drop(x, y, strength, radius);
    wakeFor(6000);
  }

  function pointAt(x, y, isMouse) {
    pointer.x = x;
    pointer.y = y;
    pointer.isOn = true;
    pointer.until = isMouse ? Infinity : performance.now() + 1100;
    pointer.sideways = clamp(x / (width / 2), -1, 1);
    pointer.upward = clamp(y / (height / 2), -1, 1);
    wakeFor(6000);
  }

  /** The place on the sheet under a pointer event. */
  function onSheet(event) {
    const box = canvas.getBoundingClientRect();
    return [event.clientX - box.left - width / 2, height / 2 - (event.clientY - box.top)];
  }

  window.addEventListener("pointermove", (event) => {
    if (!active) return;
    const [x, y] = onSheet(event);
    if (pointer.isOn || bulge.size > 0.05) {
      const travel = Math.min(50, Math.hypot(x - pointer.x, y - pointer.y));
      if (travel > 1.5) drop(x, y, travel * 0.07 * reach, 12 + 20 * reach);
    } else {
      bulge.x = x;
      bulge.y = y;
    }
    pointAt(x, y, event.pointerType === "mouse");
  }, { passive: true });

  window.addEventListener("pointerdown", (event) => {
    if (!active) return;
    const [x, y] = onSheet(event);
    if (y < -height / 2 - 40) return; // below the sheet
    drop(x, y, -26 * reach, 14 + 26 * reach);
    if (event.pointerType === "mouse") return;
    bulge.x = x;
    bulge.y = y;
    pointAt(x, y, false);
  }, { passive: true });

  document.documentElement.addEventListener("pointerleave", (event) => {
    if (event.pointerType !== "mouse") return;
    pointer.isOn = false;
    pointer.sideways = pointer.upward = 0;
    wakeFor(3000);
  });

  // Scrolling sends a row of waves up the sheet from its lower edge.
  window.addEventListener("scroll", () => {
    const moved = window.scrollY - lastScroll;
    lastScroll = window.scrollY;
    if (!active || !water || Math.abs(moved) < 2) return;
    const strength = clamp(moved * 0.1, -6, 6) * reach;
    const row = Math.min(water.rows - 3, Math.round((water.top + height / 2 - 40) / water.cell));
    const heights = water.heights();
    for (let i = 1; i < water.cols - 1; i++) {
      const push = strength * (0.65 + 0.35 * Math.sin(i * water.cell * 0.021 + window.scrollY * 0.01));
      heights[row * water.cols + i] += push;
      heights[(row - 1) * water.cols + i] += push * 0.6;
    }
    wakeFor(6000);
  }, { passive: true });

  // ===== Drawing =====
  const turn = { yaw: 0, pitch: 0 };
  const lampAt = { x: -0.5, y: 0.6 };
  let lastTime = 0;
  let unspentTime = 0;
  let bornAt = 0;
  let nextIdleDrop = 0;

  const wantedYaw = () => pointer.sideways * 0.085 + (pointer.isOn ? 0 : Math.sin(lastTime * 0.00042) * 0.035);

  /** With nothing to point with, a small drop falls now and then, so the sheet
   * is never dead. */
  function dropWhenIdle(time) {
    if (time < nextIdleDrop) return;
    nextIdleDrop = time + 3400 + Math.random() * 2600;
    if (pointer.isOn) return;
    const side = Math.random() < 0.5 ? -1 : 1;
    drop((Math.random() - 0.5) * width * 0.8, (Math.random() - 0.35) * height * 0.6, side * 7 * reach, 16 + 26 * reach);
  }

  /** Raise the drawn sheet to the waves plus the bulge under the pointer, and
   * tilt its light to match. Returns how much the water still moves. */
  function shapeSheet() {
    const { cols, rows, cell, left, top } = water;
    const heights = water.heights();
    const rise = 21 * reach * bulge.size;
    const spread = Math.max(84, typeSize * 0.9) ** 2;
    let motion = 0;
    for (let j = 0, k = 0; j < rows; j++) {
      const y = top - j * cell;
      for (let i = 0; i < cols; i++, k++) {
        let z = heights[k];
        motion += Math.abs(z);
        if (rise > 0.05) {
          const x = left + i * cell;
          z += rise * Math.exp(-((x - bulge.x) ** 2 + (y - bulge.y) ** 2) / spread);
        }
        // A wave too small to see is no wave: the calm sheet lies flat.
        const size = Math.abs(z);
        surface[k] = size < 0.3 ? 0 : (z * (size - 0.3)) / size;
      }
    }
    const { position, normal } = sheet.geometry.attributes;
    for (let j = 0, k = 0; j < rows; j++) {
      for (let i = 0; i < cols; i++, k++) {
        const slopeX = (surface[i < cols - 1 ? k + 1 : k] - surface[i > 0 ? k - 1 : k]) / (2 * cell);
        const slopeY = (surface[j > 0 ? k - cols : k] - surface[j < rows - 1 ? k + cols : k]) / (2 * cell);
        const scale = 1 / Math.sqrt(slopeX ** 2 + slopeY ** 2 + 1 / STEEPNESS ** 2);
        position.array[k * 3 + 2] = surface[k];
        normal.array[k * 3] = -slopeX * scale;
        normal.array[k * 3 + 1] = -slopeY * scale;
        normal.array[k * 3 + 2] = scale / STEEPNESS;
      }
    }
    position.needsUpdate = normal.needsUpdate = true;
    return motion / (cols * rows);
  }

  function heightAt(x, y) {
    const i = Math.round((x - water.left) / water.cell);
    const j = Math.round((water.top - y) / water.cell);
    return i < 1 || j < 1 || i > water.cols - 2 || j > water.rows - 2 ? 0 : surface[j * water.cols + i];
  }

  function spring(part, target, seconds) {
    part.speed += ((target - part.value) * 110 - part.speed * 10) * seconds;
    part.value += part.speed * seconds;
  }

  /** How high a letter must float, at its tilt, for the sheet to touch it
   * nowhere: a wave over any part of a letter would make the word unreadable. */
  function clearance(float, scale, tipX, tipY) {
    const { min, max } = float.mesh.geometry.boundingBox;
    let lift = -Infinity;
    for (let row = 0; row <= 6; row++) {
      const dy = (min.y + ((max.y - min.y) * row) / 6) * scale;
      for (let col = 0; col <= 4; col++) {
        const dx = (min.x + ((max.x - min.x) * col) / 4) * scale;
        const tilted = dy * Math.sin(tipX) - dx * Math.sin(tipY);
        lift = Math.max(lift, heightAt(float.x + dx, float.y + dy) - tilted);
      }
    }
    return lift;
  }

  /** Each letter lies on the sheet and rides it, never below it. When the page
   * opens they grow out of the paper, one after the other. */
  function placeLetters(seconds) {
    const scale = typeSize / UNITS_PER_EM;
    const age = performance.now() - bornAt;
    floats.forEach((float, index) => {
      const halfWidth = float.width * scale * 0.4;
      const halfHeight = CAP_HEIGHT * scale * 0.4;
      const west = heightAt(float.x - halfWidth, float.y);
      const east = heightAt(float.x + halfWidth, float.y);
      const south = heightAt(float.x, float.y - halfHeight);
      const north = heightAt(float.x, float.y + halfHeight);
      spring(float.height, (west + east + south + north) / 4, seconds);
      spring(float.tipX, Math.atan((north - south) / (2 * halfHeight)) * 1.4, seconds);
      spring(float.tipY, -Math.atan((east - west) / (2 * halfWidth)) * 1.4, seconds);
      const grown = 1 - (1 - clamp((age - 150 - index * 55) / 900, 0, 1)) ** 3;
      const tipX = float.tipX.value * grown;
      const tipY = float.tipY.value * grown;
      const rest = Math.max(float.height.value, clearance(float, scale, tipX, tipY));
      float.mesh.scale.set(scale, scale, scale * Math.max(0.02, grown));
      float.mesh.position.set(float.x, float.y, rest + typeSize * 0.014 * grown + 0.4);
      float.mesh.rotation.set(tipX, tipY, 0);
    });
  }

  /** The stage turns a little toward the pointer and leans back as the visitor
   * scrolls away. The lamp moves too, so the shadows swing. */
  function turnStage(seconds) {
    const away = clamp(window.scrollY / height, 0, 1);
    const ease = Math.min(1, seconds * 3.5);
    turn.yaw += (wantedYaw() - turn.yaw) * ease;
    turn.pitch += (-pointer.upward * 0.05 - 0.012 - away * 0.16 - turn.pitch) * ease;
    stage.rotation.set(turn.pitch, turn.yaw, 0);
    uniforms.uFlow.value.set(turn.yaw * 4.5, away * 1.4 - turn.pitch * 4);

    lampAt.x += (-0.5 + 1.1 * pointer.sideways - lampAt.x) * Math.min(1, seconds * 3);
    lampAt.y += (0.6 + 0.5 * pointer.upward - lampAt.y) * Math.min(1, seconds * 3);
    const length = Math.hypot(lampAt.x, lampAt.y) || 1;
    const sideways = (LAMP_SIDEWAYS * LAMP_DISTANCE) / length;
    lamp.position.set(
      lamp.target.position.x + lampAt.x * sideways,
      lamp.target.position.y + lampAt.y * sideways,
      LAMP_FACING * LAMP_DISTANCE
    );
  }

  function frame(time) {
    if (!active || !sheet) return;
    const seconds = clamp((time - lastTime) / 1000, 0, 0.05);
    lastTime = time;
    if (time > pointer.until) pointer.isOn = false;
    bulge.size += (Number(pointer.isOn) - bulge.size) * Math.min(1, seconds * 5);
    bulge.x += (pointer.x - bulge.x) * Math.min(1, seconds * 11);
    bulge.y += (pointer.y - bulge.y) * Math.min(1, seconds * 11);
    dropWhenIdle(time);

    const isSettled = Math.abs(bulge.size - Number(pointer.isOn)) < 0.004 && Math.abs(turn.yaw - wantedYaw()) < 0.0005;
    if (performance.now() > Math.max(awakeUntil, bornAt + 2200) && isSettled) return;

    // The water keeps one speed on every screen: 60 steps a second.
    unspentTime = Math.min(unspentTime + seconds, 0.05);
    for (; unspentTime >= 1 / 60; unspentTime -= 1 / 60) water.step();
    if (shapeSheet() > 0.03) wakeFor(500);
    placeLetters(seconds);
    turnStage(seconds);
    renderer.render(scene, camera);
  }

  return {
    layout,
    frame,
    drop,
    setActive(isActive) {
      active = isActive;
      if (!isActive) return;
      lastTime = performance.now();
      nextIdleDrop = lastTime + 2600;
      wakeFor(5000);
    },
    /** When the page opens: a breath of wind crosses the sheet from the left,
     * and a ring starts under the words while the letters grow. */
    greet() {
      bornAt = performance.now();
      setTimeout(() => {
        const heights = water.heights();
        const col = Math.max(1, Math.round((-width / 2 - water.left) / water.cell));
        for (let j = 1; j < water.rows - 1; j++) {
          const push = 9 * reach * (0.6 + 0.4 * Math.sin(j * water.cell * 0.017));
          heights[j * water.cols + col] += push;
          heights[j * water.cols + col + 1] += push * 0.6;
        }
        wakeFor(7000);
      }, 250);
      setTimeout(() => {
        const middle = floats[Math.floor(floats.length * 0.62)];
        drop(middle.x, middle.y + typeSize * 0.3, -18 * reach, 20 + 34 * reach);
      }, 700);
    },
  };
}
