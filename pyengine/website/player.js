// Draws what the Python player sends each frame, and sends back what the visitor does.
"use strict";
const config = window.PYENGINE;
const stage = document.getElementById("stage"), status = document.getElementById("status");
let player = null, events = [], last = 0;
const shown = new Map();   // window id -> its elements
const meshes = new Map(), images = new Map(), sounds = new Map();
const say = (line) => { console.log(line); const log = document.getElementById("log");
  log.textContent += line + "\n"; if (line.startsWith("Error")) log.hidden = false; };
const rgb = (c, a = 1) => `rgba(${c.map(v => Math.round(v * 255)).join(",")},${a})`;
const asset = (name) => "assets/" + name.split("/").map(encodeURIComponent).join("/");
const image = (name) => {
  if (!images.has(name)) { const i = new Image(); i.src = asset(name); images.set(name, i); }
  return images.get(name);
};

// -- the interface ------------------------------------------------------------
const TAGS = {button: "button", label: "div", text: "input", check: "label", slider: "input",
              progress: "div", image: "div", grid: "div", frame: "div"};

function make(item) {
  const el = document.createElement(item.kind === "text" && item.multiline ? "textarea" : TAGS[item.kind]);
  el.className = "w " + item.kind;
  const send = (t, more) => events.push({t, id: item.id, ...more});
  if (item.kind === "button") el.addEventListener("click", () => send("click"));
  if (item.kind === "text") {
    el.addEventListener("input", () => send("text", {v: el.value}));
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (el.tagName === "INPUT" || e.ctrlKey || e.metaKey)) send("submit");
    });
  }
  if (item.kind === "check") {
    el.append(Object.assign(document.createElement("input"), {type: "checkbox"}), document.createElement("span"));
    el.firstChild.addEventListener("change", () => send("check", {v: el.firstChild.checked}));
  }
  if (item.kind === "slider") {
    el.type = "range";
    el.addEventListener("input", () => send("slide", {v: Number(el.value)}));
  }
  if (item.kind === "progress") el.append(document.createElement("i"), document.createElement("span"));
  return el;
}

function update(el, item) {
  const s = el.style;
  const [x, y, w, h] = item.box;
  Object.assign(s, {left: x + "px", top: y + "px", width: Math.max(0, w) + "px", height: Math.max(0, h) + "px",
    fontSize: Math.max(1, item.text_size) + "px", fontWeight: item.bold ? "bold" : "normal",
    color: item.text_color, background: item.background, borderRadius: item.corner_radius + "px",
    border: item.border_color ? `${item.border_width}px solid ${item.border_color}` : "",
    opacity: 1 - item.transparency, zIndex: item.z_index || ""});
  el.title = item.tooltip;
  if ("disabled" in el) el.disabled = !item.enabled;
  if (item.kind === "button") {
    el.textContent = item.text;
    if (item.image) el.prepend(Object.assign(new Image(), {src: asset(item.image)}));
    el.onpointerenter = () => { if (item.hover_color) s.background = item.hover_color; };
    el.onpointerleave = () => { s.background = item.background; };
  }
  if (item.kind === "label") {
    el.textContent = item.text;
    s.justifyContent = {left: "flex-start", center: "center", right: "flex-end"}[item.align];
    s.alignItems = {top: "flex-start", center: "center", bottom: "flex-end"}[item.vertical_align];
    s.whiteSpace = item.wrap ? "pre-wrap" : "pre";
  }
  if (item.kind === "text") {
    if (el.tagName === "INPUT") el.type = item.password ? "password" : "text";
    if (el.value !== item.text) el.value = item.text;
    el.placeholder = item.placeholder; el.readOnly = item.read_only; s.textAlign = item.align;
  }
  if (item.kind === "check") { el.firstChild.checked = item.checked; el.lastChild.textContent = item.text; }
  if (item.kind === "slider") {
    el.min = item.minimum; el.max = item.maximum; el.step = item.step > 0 ? item.step : "any";
    if (Number(el.value) !== item.value) el.value = item.value;
    el.classList.toggle("vertical", item.vertical);
  }
  if (item.kind === "progress") {
    const share = Math.max(0, Math.min(1, (item.value - item.minimum) / (item.maximum - item.minimum || 1)));
    el.firstChild.style.width = share * 100 + "%";
    el.firstChild.style.background = item.bar_color;
    el.lastChild.textContent = item.show_text ? Math.round(share * 100) + "%" : "";
  }
  if (item.kind === "image") {
    s.backgroundImage = item.image ? `url("${asset(item.image)}")` : "";
    s.backgroundSize = {stretch: "100% 100%", fit: "contain", fill: "cover"}[item.fit];
  }
  if (item.kind === "grid") grid(el, item);
}

const column = (n) => (n >= 26 ? column(Math.floor(n / 26) - 1) : "") + String.fromCharCode(65 + n % 26);

function grid(el, item) {
  const [rows, columns] = item.size;
  if (el.dataset.size !== String(item.size)) {
    el.dataset.size = item.size;
    const table = document.createElement("table");
    const head = table.insertRow();
    head.append(document.createElement("th"));
    for (let c = 0; c < columns; c++) head.append(Object.assign(document.createElement("th"), {textContent: column(c)}));
    for (let r = 0; r < rows; r++) {
      const row = table.insertRow();
      row.append(Object.assign(document.createElement("th"), {textContent: r + 1}));
      for (let c = 0; c < columns; c++) {
        const input = document.createElement("input"), ref = column(c) + (r + 1);
        input.dataset.ref = ref;
        input.addEventListener("focus", () => { input.value = input.dataset.typed || "";
          events.push({t: "choose", id: item.id, ref}); });
        input.addEventListener("blur", () => { events.push({t: "cell", id: item.id, ref, v: input.value});
          input.dataset.typed = input.value; });
        input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); });
        row.insertCell().append(input);
      }
    }
    el.replaceChildren(table);
  }
  for (const input of el.querySelectorAll("input")) {
    const [text, typed, number] = item.cells[input.dataset.ref] || ["", "", 0];
    if (document.activeElement !== input) {
      input.value = text; input.dataset.typed = typed; input.style.textAlign = number ? "right" : "left";
    }
  }
}

// Keeps the page's elements in step with the list, touching only what changed.
function sync(parent, items, kept) {
  const wanted = new Set(items.map(i => i.id));
  for (const [id, entry] of kept) if (!wanted.has(id)) { entry.el.remove(); kept.delete(id); }
  for (const item of items) {
    const {inside, ...own} = item;
    const key = JSON.stringify(own);
    let entry = kept.get(item.id);
    if (entry && entry.multiline !== item.multiline) { entry.el.remove(); entry = null; }
    if (!entry) {
      entry = {el: make(item), kids: new Map(), key: "", multiline: item.multiline};
      kept.set(item.id, entry); parent.append(entry.el);
    }
    if (entry.key !== key) { entry.key = key; update(entry.el, item); }
    if (item.kind === "frame") sync(entry.el, inside, entry.kids);
  }
}

// -- the pointer and keys -----------------------------------------------------
const NAMES = {Enter: "Enter", Escape: "Escape", Backspace: "Backspace", " ": "Space", Shift: "Shift",
               ArrowLeft: "Left", ArrowRight: "Right", ArrowUp: "Up", ArrowDown: "Down"};
const typing = (e) => e.target.matches("input:not([type=checkbox]):not([type=range]), textarea");
for (const t of ["keydown", "keyup"]) addEventListener(t, (e) => {
  if (typing(e) || e.repeat) return;
  const k = NAMES[e.key] || (e.code.startsWith("Key") ? e.code.slice(3) : e.code.startsWith("Digit") ? e.code.slice(5)
            : e.key.length === 1 ? e.key.toUpperCase() : "");
  if (k) events.push({t, k, typed: NAMES[e.key] || e.key});
  if (NAMES[e.key] && e.key !== "Shift") e.preventDefault();
});
addEventListener("blur", () => events.push({t: "blur"}));
document.addEventListener("pointerlockchange", () => events.push({t: "lock", on: !!document.pointerLockElement}));

function listen(view, id) {
  const send = (t, e, more) => {
    const box = view.element.getBoundingClientRect(), scale = box.width / view.element.offsetWidth || 1;
    events.push({t, id, x: (e.clientX - box.left) / scale, y: (e.clientY - box.top) / scale, ...more});
  };
  const held = () => document.pointerLockElement === view.canvas;
  view.canvas.addEventListener("pointerdown", (e) => {
    if (view.lock && !held() && e.pointerType === "mouse") { view.canvas.requestPointerLock(); return; }
    if (!held()) view.canvas.setPointerCapture(e.pointerId);  // not allowed while locked
    send("down", e);
  });
  view.canvas.addEventListener("pointermove", (e) => {
    if (held()) events.push({t: "look", id, dx: e.movementX, dy: e.movementY});
    else send("move", e);
  });
  view.canvas.addEventListener("pointerup", (e) => send("up", e));
  view.canvas.addEventListener("wheel", (e) => { send("wheel", e, {d: e.deltaY}); e.preventDefault(); }, {passive: false});
}

// -- two dimensions -----------------------------------------------------------
const tinted = document.createElement("canvas");
function draw2d(canvas, scene, width, height, ratio) {
  const c = canvas.getContext("2d"), zoom = Math.max(0.01, scene.zoom), [cx, cy] = scene.centre;
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  c.fillStyle = rgb(scene.background); c.fillRect(0, 0, width, height);
  c.imageSmoothingEnabled = false;
  const at = (x, y) => [width / 2 + (x - cx) * zoom, height / 2 - (y - cy) * zoom];
  for (const [x, y, w, h, turn, r, g, b, alpha, name, flipX, flipY, plain] of scene.quads) {
    c.save(); c.globalAlpha = alpha; c.translate(...at(x, y)); c.rotate(-turn * Math.PI / 180);
    c.scale(flipX ? -zoom : zoom, flipY ? -zoom : zoom);
    const picture = name ? image(name) : null;
    if (picture && picture.complete && picture.naturalWidth) {
      let source = picture;
      if (plain) {  // tinted by its colour
        tinted.width = picture.naturalWidth; tinted.height = picture.naturalHeight;
        const t = tinted.getContext("2d");
        t.drawImage(picture, 0, 0);
        t.globalCompositeOperation = "multiply"; t.fillStyle = rgb([r, g, b]); t.fillRect(0, 0, tinted.width, tinted.height);
        t.globalCompositeOperation = "destination-in"; t.drawImage(picture, 0, 0);
        source = tinted;
      }
      c.drawImage(source, -w / 2, -h / 2, w, h);
    } else { c.fillStyle = rgb([r, g, b]); c.fillRect(-w / 2, -h / 2, w, h); }
    c.restore();
  }
  for (const [x, y, size, r, g, b, alpha, glow] of scene.sparks) {
    c.globalCompositeOperation = glow ? "lighter" : "source-over";
    c.fillStyle = rgb([r, g, b], alpha);
    const [px, py] = at(x, y);
    c.fillRect(px - size * zoom / 2, py - size * zoom / 2, size * zoom, size * zoom);
  }
  c.globalCompositeOperation = "source-over";
}

function tags(canvas, list, ratio) {
  const c = canvas.getContext("2d");
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  c.textAlign = "center";
  for (const [x, y, text, colour, size, health] of list) {
    if (health !== null) {
      c.fillStyle = "rgba(0,0,0,.65)"; c.fillRect(x - 25, y - 6, 50, 7);
      c.fillStyle = `hsl(${health * 120},75%,50%)`; c.fillRect(x - 24, y - 5, 48 * health, 5);
      continue;
    }
    c.font = `bold ${size}px sans-serif`;
    c.fillStyle = "rgba(0,0,0,.7)"; c.fillText(text, x + 1, y - size * 0.5 + 1);
    c.fillStyle = `rgb(${colour.join(",")})`; c.fillText(text, x, y - size * 0.5);
  }
}

// -- three dimensions ---------------------------------------------------------
// The shaders are the desktop's own (shaders.js is written from them when the site is built).
const S = window.PYENGINE_SHADERS;
const SPARK = [`#version 300 es
in vec3 place; in vec4 shade; uniform mat4 camera; out vec4 c;
void main() { c = shade; gl_Position = camera * vec4(place, 1.0); }`, `#version 300 es
precision mediump float; in vec4 c; out vec4 result; void main() { result = c; }`];
const SHADOW_SIZE = 2048;

function program(gl, vertex, fragment) {
  const made = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source); gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) say("Error: " + gl.getShaderInfoLog(shader));
    gl.attachShader(made, shader);
  }
  gl.linkProgram(made);
  if (!gl.getProgramParameter(made, gl.LINK_STATUS)) say("Error: " + gl.getProgramInfoLog(made));
  const names = new Map();
  return {made, uniform: (n) => names.get(n) ?? names.set(n, gl.getUniformLocation(made, n)).get(n),
          attribute: (n) => gl.getAttribLocation(made, n)};
}

// A picture of how far away things are, which the shader compares against.
function depthPicture(gl, size) {
  const texture = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, texture);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, size, size, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
  for (const [name, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
      [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE]]) gl.texParameteri(gl.TEXTURE_2D, name, value);
  return texture;
}

function setup(gl) {
  const sky = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, sky);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const shadow = depthPicture(gl, SHADOW_SIZE), target = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, target);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, shadow, 0);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  const noLamps = depthPicture(gl, 1);
  gl.bindTexture(gl.TEXTURE_2D, null);  // or the picture sampler would find a depth picture
  return {solid: program(gl, S.vertex, S.fragment), depth: program(gl, S.depthVertex, S.depthFragment),
          sky: program(gl, S.skyVertex, S.skyFragment), spark: program(gl, ...SPARK),
          skyBuffer: sky, sparkBuffer: gl.createBuffer(), buffers: new Map(),
          shadow, target, noLamps};
}

function use(gl, p, buffer, layout) {
  gl.useProgram(p.made);
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  for (let i = 0; i < 8; i++) gl.disableVertexAttribArray(i);
  const stride = layout.reduce((sum, [, n]) => sum + n * 4, 0);
  let offset = 0;
  for (const [name, n] of layout) {
    const where = p.attribute(name);
    if (where >= 0) { gl.enableVertexAttribArray(where); gl.vertexAttribPointer(where, n, gl.FLOAT, false, stride, offset); }
    offset += n * 4;
  }
}

const LAYOUT = [["position", 3], ["normal", 3]];

function draw3d(view, scene, ratio) {
  const gl = view.gl, g = view.made, canvas = view.canvas;
  gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.depthMask(true);
  gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, null);
  if (scene.sun_view) {  // what the sun sees, for its shadows
    gl.bindFramebuffer(gl.FRAMEBUFFER, g.target);
    gl.viewport(0, 0, SHADOW_SIZE, SHADOW_SIZE);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(g.depth.made);
    gl.uniformMatrix4fv(g.depth.uniform("camera"), false, scene.sun_view);
    for (const [name, model, , , , , , casts] of scene.draws) {
      const mesh = g.buffers.get(name);
      if (!casts || !mesh) continue;
      use(gl, g.depth, mesh.buffer, LAYOUT);
      gl.uniformMatrix4fv(g.depth.uniform("model"), false, model);
      gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }
  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.clearColor(...scene.clear, 1);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  if (scene.draw_sky) {
    gl.disable(gl.DEPTH_TEST);
    use(gl, g.sky, g.skyBuffer, [["position", 2]]);
    const wide = scene.tan * canvas.width / canvas.height;
    for (const [n, v] of [["sky_top", scene.sky[0]], ["sky_horizon", scene.sky[1]], ["sun", scene.sun],
                          ["sun_color", scene.sun_color], ["forward", scene.forward],
                          ["right", scene.right.map(c => c * wide)], ["up", scene.up.map(c => c * scene.tan)]])
      gl.uniform3fv(g.sky.uniform(n), v);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.DEPTH_TEST);
  }
  const p = g.solid, u = p.uniform;
  gl.useProgram(p.made);
  gl.uniformMatrix4fv(u("camera"), false, scene.camera);
  for (const [n, v] of [["eye", scene.eye], ["sun", scene.sun], ["sun_color", scene.sun_color],
                        ["ambient", scene.ambient], ["sky_top", scene.sky[0]], ["sky_horizon", scene.sky[1]],
                        ["fog_color", scene.fog ? scene.fog.slice(0, 3) : [0, 0, 0]]]) gl.uniform3fv(u(n), v);
  gl.uniform2fv(u("fog"), scene.fog ? scene.fog.slice(3) : [0, 0]);
  gl.uniform1f(u("moment"), performance.now() / 1000 % 3600);
  gl.uniform1i(u("textured"), 0); gl.uniform1i(u("mapped"), 0); gl.uniform1f(u("tile"), 0);
  gl.uniform1i(u("shadowed"), scene.sun_view ? 1 : 0);
  if (scene.sun_view) gl.uniformMatrix4fv(u("sun_view"), false, scene.sun_view);
  gl.uniform1i(u("picture"), 0); gl.uniform1i(u("shadow_map"), 1); gl.uniform1i(u("lamp_map"), 2);
  gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, g.shadow);
  gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, g.noLamps);
  gl.uniform1i(u("lights"), scene.lights.length);
  scene.lights.forEach((l, i) => {
    gl.uniform4fv(u(`light_place[${i}]`), l.slice(0, 4));
    gl.uniform4fv(u(`light_color[${i}]`), l.slice(4, 8));
    gl.uniform4f(u(`light_aim[${i}]`), l[8], l[9], l[10], -1);  // lamps cast no shadows here
  });
  const clear = (d) => d[3] < 1 || d[4] === S.glass || d[4] === S.water;
  const far = (d) => Math.hypot(d[1][12] - scene.eye[0], d[1][13] - scene.eye[1], d[1][14] - scene.eye[2]);
  const list = [...scene.draws.filter(d => !clear(d)), ...scene.draws.filter(clear).sort((a, b) => far(b) - far(a))];
  let bound = null;
  for (const draw of list) {
    const [name, model, color, alpha, material, turn, extent, , land] = draw;
    const mesh = g.buffers.get(name);
    if (!mesh) continue;
    if (clear(draw)) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); }
    if (bound !== name) { use(gl, p, mesh.buffer, LAYOUT); bound = name; }
    gl.uniformMatrix4fv(u("model"), false, model);
    gl.uniformMatrix3fv(u("turn"), false, turn);
    gl.uniform3fv(u("extent"), extent);
    gl.uniform3fv(u("color"), color);
    gl.uniform1f(u("alpha"), alpha);
    gl.uniform1i(u("material"), material);
    if (land) { gl.uniform1f(u("high_at"), land[0]); gl.uniform3fv(u("cliff_color"), land[1]);
                gl.uniform3fv(u("high_color"), land[2]); }
    gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
  }
  const data = [];
  for (const [x, y, z, size, r, gr, b, a] of scene.sparks)
    for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]])
      data.push(...[x, y, z].map((v, k) => v + (scene.right[k] * i + scene.up[k] * j) * size / 2), r, gr, b, a);
  if (data.length) {
    gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
    gl.bindBuffer(gl.ARRAY_BUFFER, g.sparkBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STREAM_DRAW);
    use(gl, g.spark, g.sparkBuffer, [["place", 3], ["shade", 4]]);
    gl.uniformMatrix4fv(g.spark.uniform("camera"), false, scene.camera);
    gl.drawArrays(gl.TRIANGLES, 0, data.length / 7);
  }
}

// -- windows, sounds, the loop ------------------------------------------------
function layer(element, name) {
  const canvas = document.createElement("canvas");
  canvas.className = name;
  element.append(canvas);
  return canvas;
}

// On slow graphics the world is drawn with fewer pixels, until the frames keep up.
let sharp = 1, slow = 0;
function keepUp(seconds) {
  if (seconds <= 0 || seconds >= 0.1) return;  // just started, or the page was hidden
  slow = Math.max(0, slow + seconds - 0.022);
  if (slow > 0.6 && sharp > 0.5) { sharp *= 0.8; slow = 0; }
}

function window_(item) {
  let view = shown.get(item.id);
  if (!view) {
    const element = document.createElement("section");
    stage.append(element);
    view = {element, kids: new Map(), size: ""};
    shown.set(item.id, view);
    if (item.world) {
      view.canvas = layer(element, "world");
      view.over = layer(element, "over");
      listen(view, item.id);
    }
  }
  // A window that may be resized fills the page; others keep their size, shrunk to fit.
  const width = item.fill ? innerWidth : item.width, height = item.fill ? innerHeight : item.height;
  const scale = item.fill ? 1 : Math.min(1, innerWidth / width, innerHeight / height);
  Object.assign(view.element.style, {width: width + "px", height: height + "px", zoom: scale,
                                     background: item.background});
  if (view.size !== width + "x" + height) {
    view.size = width + "x" + height;
    events.push({t: "size", id: item.id, w: width, h: height});
  }
  view.lock = item.lock;
  if (!item.lock && view.canvas && document.pointerLockElement === view.canvas) document.exitPointerLock();
  sync(view.element, item.inside, view.kids);
  if (!item.scene) return;
  const ratio = Math.min(2, devicePixelRatio || 1) * sharp, s = item.scene;
  for (const canvas of [view.canvas, view.over]) {
    const w = Math.round(width * ratio), h = Math.round(height * ratio);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  }
  view.over.getContext("2d").clearRect(0, 0, view.over.width, view.over.height);
  if (s.camera) {
    if (!view.gl) { view.gl = view.canvas.getContext("webgl2"); view.made = setup(view.gl); }
    for (const [name, data] of Object.entries(s.meshes)) {
      if (!Array.isArray(data) || typeof data[0] !== "number") continue;
      const buffer = view.gl.createBuffer();
      view.gl.bindBuffer(view.gl.ARRAY_BUFFER, buffer);
      view.gl.bufferData(view.gl.ARRAY_BUFFER, new Float32Array(data), view.gl.STATIC_DRAW);
      view.made.buffers.set(name, {buffer, count: data.length / 6});
    }
    draw3d(view, s);
  } else draw2d(view.canvas, s, width, height, ratio);
  tags(view.over, s.tags, ratio);
}

let ears = null;  // Web Audio, for sounds that have a side
for (const t of ["pointerdown", "keydown"]) addEventListener(t, () => ears && ears.resume());

function sound([what, id, ...rest]) {
  const had = sounds.get(id);
  if (what === "mix") {
    if (!had) return;
    const [volume, side] = rest;
    had.audio.volume = volume;
    if (had.panner && side !== null) had.panner.pan.value = side;
    return;
  }
  if (had) had.audio.pause();
  const [file, volume, side, loop, speed] = rest;
  if (what !== "play" || !file) return;
  const audio = new Audio(asset(file)), entry = {audio};
  Object.assign(audio, {volume, loop, playbackRate: speed});
  if (side !== null) {
    ears = ears || new AudioContext();
    entry.panner = ears.createStereoPanner();
    entry.panner.pan.value = side;
    ears.createMediaElementSource(audio).connect(entry.panner).connect(ears.destination);
  }
  audio.play().catch(() => addEventListener("pointerdown", () => audio.play(), {once: true}));
  sounds.set(id, entry);
}

function tick(now) {
  const seconds = Math.min(0.1, (now - last) / 1000 || 0);
  keepUp((now - last) / 1000);
  last = now;
  const sent = events;
  events = [];
  let frame;
  try { frame = JSON.parse(player.frame(JSON.stringify(sent), seconds)); }
  catch (error) { say("Error: " + error.message); return; }
  frame.log.forEach(say);
  const ids = new Set(frame.windows.map(w => w.id));
  for (const [id, view] of shown) if (!ids.has(id)) { view.element.remove(); shown.delete(id); }
  frame.windows.forEach(window_);
  if (frame.windows[0]) document.title = frame.windows[0].title;
  frame.sounds.forEach(sound);
  window.PYENGINE_FRAMES = (window.PYENGINE_FRAMES || 0) + 1;
  requestAnimationFrame(tick);
}

async function start() {
  const pyodide = await loadPyodide({indexURL: config.pyodide, stderr: say});
  status.textContent = "Loading the game...";
  await pyodide.loadPackage(["cffi", config.pymunk]);
  const bytes = await (await fetch("game.zip")).arrayBuffer();
  pyodide.unpackArchive(bytes, "zip", {extractDir: "/game"});
  pyodide.globals.set("say", say);
  pyodide.globals.set("keep", {
    get: (k) => localStorage.getItem(config.id + "/" + k) ?? undefined,  // null is not None
    set: (k, v) => localStorage.setItem(config.id + "/" + k, v)});
  player = pyodide.runPython(`
import sys
sys.path.insert(0, "/game")
from pyengine.website.browser import Player

class Keep:
    def get(self, key):
        return keep.get(key)
    def __setitem__(self, key, value):
        keep.set(key, value)

Player("/game/project", say, Keep())
`);
  status.remove();
  requestAnimationFrame(tick);
}
start().catch((error) => { status.textContent = "This game could not start: " + error.message; say("Error: " + error); });
