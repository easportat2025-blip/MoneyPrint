import * as THREE from 'three';

const job = await fetch('/job.json').then((r) => r.json());
const W = job.width;
const H = job.height;
const FPS = job.fps;
const DUR = job.durations;
const SCENES = job.scenes;
const CAST = job.cast;
const OVERLAY = job.overlay || {};
const WORLD = job.world && job.world.enabled ? job.world : null;
const ROBLOX = true;

const SFX = {
  pop: 'BỐP!', whoosh: 'VÙ!', boom: 'RẦM!', ding: 'TING!',
  gasp: 'HÍT!', laugh: 'HA HA!', none: '',
};

const BG = {
  town_street: 0x8fd3ff, market: 0x9fd8ff, school: 0x9fd8ff,
  park: 0x9fd8ff, alley: 0x9aa7b4, sky: 0x6fc3ff,
  classroom: 0xd9c9a3, shop: 0xf6e3b4, house: 0xf2d9c8,
  kitchen: 0xf2e6d8, bedroom: 0xe8d9d0,
};

let renderer;
let scene;
let camera;
let stage;
let setGroup;
let charGroup;
let propGroup;
let currentScene = -1;
let currentSetIsWorld = false;
const settingUses = new Map();
let currentProp = null;
let currentPropBaseY = 0;
let speakerX = 0;
let camFollowX = 0;
let camFollowInit = false;
let hemiLight;
let ambientLight;
let sunLight;
let rimLight;
let fillLight;
let rainGroup = null;

function init() {
  renderer = new THREE.WebGLRenderer({
    antialias: true,
    preserveDrawingBuffer: true,
    alpha: false,
    powerPreference: 'high-performance',
  });
  renderer.setPixelRatio(1);
  renderer.setSize(W, H, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  // ACES desaturates and clips once exposure climbs; a lower exposure keeps
  // the flat Toy-brick colours rich instead of washing them to pastel.
  renderer.toneMappingExposure = 1.28;
  document.getElementById('canvas').appendChild(renderer.domElement);

  scene = new THREE.Scene();
  scene.background = new THREE.Color(BG.town_street);

  camera = new THREE.PerspectiveCamera(WORLD ? 45 : 38, W / H, 0.1, 100);
  camera.position.set(0, 2.9, 7.2);
  camera.lookAt(0, 2.0, 0);

  // Toy-machinima lighting: warm key from camera-left, cool rim behind the
  // characters, low ambient so the boxy shapes keep strong readable edges.
  hemiLight = new THREE.HemisphereLight(0xfff1dd, 0x4d6b4a, 1.15);
  scene.add(hemiLight);
  ambientLight = new THREE.AmbientLight(0xdce9ff, 0.26);
  scene.add(ambientLight);
  sunLight = new THREE.DirectionalLight(0xffdfa8, 3.0);
  sunLight.position.set(4.5, 10, 6.5);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.set(2048, 2048);
  sunLight.shadow.camera.left = -9;
  sunLight.shadow.camera.right = 9;
  sunLight.shadow.camera.top = 12;
  sunLight.shadow.camera.bottom = -2;
  sunLight.shadow.camera.near = 0.5;
  sunLight.shadow.camera.far = 35;
  sunLight.shadow.bias = -0.0005;
  sunLight.shadow.radius = 4.5;
  scene.add(sunLight);
  scene.add(sunLight.target);

  rimLight = new THREE.DirectionalLight(0x9ecbff, 1.45);
  rimLight.position.set(-6, 3.2, -7.5);
  scene.add(rimLight);
  fillLight = new THREE.PointLight(0xffe8c8, 0.22, 28, 2);
  fillLight.position.set(0, 3.2, 7);
  scene.add(fillLight);

  stage = new THREE.Group();
  setGroup = new THREE.Group();
  charGroup = new THREE.Group();
  propGroup = new THREE.Group();
  stage.add(setGroup, charGroup, propGroup);
  scene.add(stage);
}

function material(color, opts = {}) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness: opts.roughness ?? (ROBLOX ? 0.52 : 0.9),
    metalness: opts.metalness ?? (ROBLOX ? 0.0 : 0.02),
    flatShading: opts.flatShading ?? true,
    emissive: opts.emissive ?? 0x000000,
    emissiveIntensity: opts.emissiveIntensity ?? 0,
    transparent: opts.transparent ?? false,
    opacity: opts.opacity ?? 1,
  });
}

function mesh(geo, color, opts = {}) {
  const m = new THREE.Mesh(geo, material(color, opts));
  m.castShadow = opts.castShadow ?? true;
  m.receiveShadow = opts.receiveShadow ?? true;
  return m;
}

function addOutline(target, scale = 1.045) {
  if (ROBLOX) return null;
  const outline = new THREE.Mesh(
    target.geometry,
    new THREE.MeshBasicMaterial({ color: 0x241b16, side: THREE.BackSide }),
  );
  outline.scale.setScalar(scale);
  outline.castShadow = false;
  outline.receiveShadow = false;
  target.add(outline);
  return outline;
}

function addBox(parent, color, x, y, z, w, h, d, opts = {}) {
  const m = mesh(new THREE.BoxGeometry(w, h, d), color, opts);
  m.position.set(x, y, z);
  parent.add(m);
  return m;
}

function addCyl(parent, color, x, y, z, rt, rb, h, opts = {}) {
  const m = mesh(new THREE.CylinderGeometry(rt, rb, h, opts.segments ?? 14), color, opts);
  m.position.set(x, y, z);
  if (opts.rx) m.rotation.x = opts.rx;
  if (opts.ry) m.rotation.y = opts.ry;
  if (opts.rz) m.rotation.z = opts.rz;
  parent.add(m);
  return m;
}

function addSphere(parent, color, x, y, z, r, opts = {}) {
  const m = mesh(new THREE.SphereGeometry(r, opts.width ?? 18, opts.height ?? 12), color, opts);
  m.position.set(x, y, z);
  parent.add(m);
  return m;
}

function addCone(parent, color, x, y, z, r, h, opts = {}) {
  const m = mesh(new THREE.ConeGeometry(r, h, opts.segments ?? 12), color, opts);
  m.position.set(x, y, z);
  if (opts.rx) m.rotation.x = opts.rx;
  if (opts.rz) m.rotation.z = opts.rz;
  parent.add(m);
  return m;
}

function clearGroup(group) {
  while (group.children.length) {
    const child = group.children.pop();
    child.traverse((obj) => {
      if (obj.geometry) obj.geometry.dispose();
      if (obj.material) {
        const list = Array.isArray(obj.material) ? obj.material : [obj.material];
        for (const mat of list) mat.dispose();
      }
    });
  }
}

function addStuds(y = 0) {
  if (!ROBLOX) return;
  for (let x = -5.4; x <= 5.4; x += 1.2) {
    for (let z = -5.4; z <= 5.4; z += 1.2) {
      addCyl(setGroup, 0x8bdc86, x, y + 0.025, z, 0.13, 0.13, 0.05, {
        segments: 8, castShadow: false, roughness: 0.6,
      });
    }
  }
}

function addGround(color = 0x7ccf78, y = 0, size = 40) {
  const g = addBox(setGroup, color, 0, y - 0.1, 0, size, 0.2, size, { roughness: 1 });
  g.receiveShadow = true;
  addStuds(y);
  return g;
}

function addClouds(count = 6) {
  for (let i = 0; i < count; i += 1) {
    const g = new THREE.Group();
    const x = -9 + i * 3.4 + (i % 2) * 0.6;
    const y = 7.2 + (i % 3) * 0.7;
    const z = -12 - (i % 2) * 2;
    for (let j = 0; j < 4; j += 1) {
      addSphere(g, 0xffffff, j * 0.85 - 1.2, (j % 2) * 0.25, 0, 0.75 + (j % 3) * 0.12, {
        castShadow: false, roughness: 1,
      });
    }
    g.position.set(x, y, z);
    setGroup.add(g);
  }
}

function addSun() {
  addSphere(setGroup, 0xffe36b, -7.5, 8.6, -13, 1.35, {
    emissive: 0xffd54f, emissiveIntensity: 1.1, castShadow: false, roughness: 1,
  });
}

function addTree(x, z, scale = 1) {
  addCyl(setGroup, 0x8a5a36, x, 1.25 * scale, z, 0.18 * scale, 0.26 * scale, 2.5 * scale);
  addSphere(setGroup, 0x3fa34d, x, 3.0 * scale, z, 1.05 * scale);
  addSphere(setGroup, 0x4fbb5a, x - 0.55 * scale, 2.65 * scale, z + 0.15, 0.7 * scale);
  addSphere(setGroup, 0x2f8f42, x + 0.6 * scale, 2.8 * scale, z - 0.15, 0.75 * scale);
}

function addLamp(x, z) {
  addCyl(setGroup, 0x2e3440, x, 1.9, z, 0.09, 0.12, 3.8, { metalness: 0.4, roughness: 0.5 });
  addBox(setGroup, 0x2e3440, x, 3.75, z + 0.25, 0.12, 0.12, 0.6, { metalness: 0.4, roughness: 0.5 });
  addSphere(setGroup, 0xfff2b0, x, 3.62, z + 0.52, 0.22, {
    emissive: 0xffd54f, emissiveIntensity: 1.2, castShadow: false,
  });
}

function addWindow(x, y, z, w = 0.55, h = 0.7) {
  addBox(setGroup, 0xfff4d8, x, y, z, w + 0.12, h + 0.12, 0.07, { roughness: 0.7 });
  addBox(setGroup, 0x9ed8ff, x, y, z + 0.045, w, h, 0.05, {
    emissive: 0x5aa8d8, emissiveIntensity: 0.3, roughness: 0.4,
  });
  addBox(setGroup, 0xffffff, x, y, z + 0.08, 0.055, h, 0.035, { castShadow: false });
  addBox(setGroup, 0xffffff, x, y, z + 0.08, w, 0.055, 0.035, { castShadow: false });
  addBox(setGroup, 0xc9b18e, x, y - h / 2 - 0.08, z + 0.06, w + 0.22, 0.11, 0.2, {
    roughness: 0.9,
  });
}

function addBuilding(x, z, w, h, d, color, roofColor) {
  addBox(setGroup, color, x, h / 2, z, w, h, d, { roughness: 0.95 });
  addBox(setGroup, roofColor, x, h + 0.18, z, w + 0.35, 0.36, d + 0.35, { roughness: 0.9 });
  const cols = Math.max(2, Math.floor(w / 0.9));
  const rows = Math.max(2, Math.floor(h / 1.25));
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const wx = x - w / 2 + 0.62 + c * ((w - 1.24) / Math.max(cols - 1, 1));
      const wy = 0.95 + r * ((h - 1.5) / Math.max(rows - 1, 1));
      addWindow(wx, wy, z + d / 2 + 0.03, 0.4, 0.5);
    }
  }
  addBox(setGroup, 0x5a4030, x, 0.72, z + d / 2 + 0.05, 0.62, 1.44, 0.08, { roughness: 0.8 });
  addBox(setGroup, roofColor, x, 1.55, z + d / 2 + 0.32, 1.2, 0.12, 0.72, {
    roughness: 0.85,
  });
  addBox(setGroup, 0xfff4d8, x, 2.05, z + d / 2 + 0.05, w * 0.62, 0.42, 0.06, {
    roughness: 0.7,
  });
  addBox(setGroup, 0xd94f4f, x, 2.05, z + d / 2 + 0.1, w * 0.52, 0.25, 0.04, {
    emissive: 0x7a1f1f, emissiveIntensity: 0.2, roughness: 0.6,
  });
}

function addRoad() {
  addBox(setGroup, 0x4b515c, 0, -0.02, 2.6, 40, 0.08, 6.0, { roughness: 1 });
  addBox(setGroup, 0xc9b18e, 0, 0.0, 5.8, 40, 0.14, 2.2, { roughness: 1 });
  addBox(setGroup, 0x8d8f94, 0, 0.04, 4.75, 40, 0.1, 0.24, { roughness: 1 });
  for (let x = -12; x <= 12; x += 3.0) {
    addBox(setGroup, 0xf2d16b, x, 0.04, 2.6, 1.5, 0.06, 0.22, { roughness: 1 });
  }
  for (const x of [-10.5, -8.0, -5.5, 5.5, 8.0, 10.5]) {
    addSphere(setGroup, 0x3fa34d, x, 0.38, 6.6, 0.42, { width: 10, height: 8 });
    addSphere(setGroup, 0x4fbb5a, x + 0.35, 0.32, 6.5, 0.3, { width: 8, height: 7 });
  }
}

function buildTownStreet() {
  addGround(0x7ccf78, 0);
  addRoad();
  addBuilding(-5.4, -8.2, 3.0, 5.6, 2.2, 0xf0b35a, 0x7a4b2a);
  addBuilding(-1.7, -8.8, 2.5, 7.0, 2.0, 0x8ec9e8, 0x3d6d8c);
  addBuilding(2.1, -8.4, 2.7, 5.1, 2.1, 0xe38f93, 0x7a3d43);
  addBuilding(5.7, -8.0, 2.6, 4.2, 2.0, 0x9bd39c, 0x3f7042);
  addTree(-7.6, -2.2, 1.0);
  addTree(7.6, -2.2, 1.1);
  addLamp(-3.9, 1.2);
  addLamp(3.9, 1.2);
  addSun();
  addClouds(5);
}

function addRoom(floor, wall) {
  if (WORLD) {
    floor = hexColor(WORLD.ground_color, floor);
    wall = hexColor((WORLD.palette && WORLD.palette[2]) || WORLD.sky_color, wall);
  }
  addBox(setGroup, floor, 0, -0.1, 0, 13, 0.2, 12, { roughness: 1 });
  addBox(setGroup, wall, 0, 2.9, -4.7, 13, 5.8, 0.22, { roughness: 1 });
  addBox(setGroup, wall, -6.0, 2.9, 0, 0.22, 5.8, 11, { roughness: 1 });
  addBox(setGroup, wall, 6.0, 2.9, 0, 0.22, 5.8, 11, { roughness: 1 });
}

function addDesk(x, z) {
  addBox(setGroup, 0xc98f52, x, 1.02, z, 1.45, 0.12, 0.8, { roughness: 0.9 });
  for (const sx of [-0.55, 0.55]) {
    addBox(setGroup, 0x6b6f76, x + sx, 0.48, z, 0.1, 0.92, 0.1, { metalness: 0.3, roughness: 0.6 });
  }
  addBox(setGroup, 0x8d5c36, x, 0.55, z - 0.52, 0.7, 0.1, 0.42, { roughness: 0.9 });
}

function addRug(x, z, w, d, color) {
  addBox(setGroup, color, x, 0.02, z, w, 0.04, d, { roughness: 1 });
  addBox(setGroup, 0xfff4d8, x, 0.045, z, w * 0.78, 0.02, d * 0.78, { roughness: 1 });
}

function addPlant(x, z, scale = 1) {
  addCyl(setGroup, 0xb46a3c, x, 0.28 * scale, z, 0.2 * scale, 0.26 * scale, 0.55 * scale, {
    segments: 10,
  });
  addSphere(setGroup, 0x3fa34d, x, 0.85 * scale, z, 0.42 * scale);
  addSphere(setGroup, 0x4fbb5a, x - 0.28 * scale, 0.7 * scale, z + 0.12, 0.26 * scale);
  addSphere(setGroup, 0x2f8f42, x + 0.28 * scale, 0.78 * scale, z - 0.1, 0.24 * scale);
}

function addClock(x, y, z) {
  addCyl(setGroup, 0xfff4d8, x, y, z, 0.3, 0.3, 0.06, { rx: Math.PI / 2, segments: 18 });
  addBox(setGroup, 0x2e3440, x, y + 0.12, z + 0.04, 0.035, 0.2, 0.03, { castShadow: false });
  addBox(setGroup, 0x2e3440, x + 0.08, y, z + 0.04, 0.16, 0.035, 0.03, { castShadow: false });
}

function addPoster(x, y, z, color) {
  addBox(setGroup, 0xfff4d8, x, y, z, 0.9, 1.15, 0.05, { roughness: 0.8 });
  addBox(setGroup, color, x, y + 0.1, z + 0.03, 0.7, 0.65, 0.03, {
    emissive: color, emissiveIntensity: 0.08, roughness: 0.7,
  });
}

function buildClassroom() {
  addRoom(0xb98a58, 0xd9c9a3);
  addRug(0, 0.2, 3.6, 2.2, 0x7a3d43);
  addPlant(-4.6, -2.6, 0.9);
  addPoster(4.6, 2.7, -4.5, 0x7ccf78);
  addBox(setGroup, 0x1f5b3b, 0, 2.7, -4.52, 7.4, 3.3, 0.1, { roughness: 0.95 });
  addBox(setGroup, 0x7a4a2c, 0, 1.0, -4.5, 7.7, 0.14, 0.18, { roughness: 0.9 });
  addBox(setGroup, 0xfff4d0, -2.6, 3.35, -4.48, 1.5, 0.08, 0.04, { castShadow: false });
  addBox(setGroup, 0xfff4d0, -2.0, 2.95, -4.48, 1.0, 0.07, 0.04, { castShadow: false });
  addDesk(-2.2, -0.9);
  addDesk(2.2, -0.9);
  addBox(setGroup, 0x9ed8ff, 5.85, 2.9, -1.5, 0.05, 1.8, 2.4, {
    emissive: 0x6bb8e8, emissiveIntensity: 0.35, transparent: true, opacity: 0.75,
  });
}

function buildShop(variant = 0) {
  const shift = ((variant % 3) - 1) * 0.35;
  const tone = (variant + EP_SEED) % 3;
  const walls = [0xf6e3b4, 0xf0dcc0, 0xe8d2b0];
  addRoom(0xb88755, walls[tone]);
  addPoster(-4.6, 2.65, -4.45, [0x7ccf78, 0x5fb5e8, 0xf2c94c][tone]);
  addClock(3.6 + shift, 3.3, -4.45);
  addPlant(-4.7 + shift, -2.7 + (variant % 2) * 0.35, 1.0);
  for (const y of [1.0, 2.05, 3.1]) {
    addBox(setGroup, 0x8a5a34, shift, y, -4.35, 8.5, 0.16, 0.55, { roughness: 0.9 });
    for (let i = 0; i < 7; i += 1) {
      const colors = [0xef6c5a, 0x5fb5e8, 0xf2c94c, 0x7ccf78, 0xd98ad9];
      addBox(setGroup, colors[(i + tone) % colors.length], shift - 3.0 + i * 1.0, y + 0.3, -4.15, 0.45, 0.55, 0.3, {
        roughness: 0.7,
      });
    }
  }
  addBox(setGroup, 0x9a6338, shift * 0.5, 0.95, -1.35, 5.6, 0.22, 1.1, { roughness: 0.9 });
  addBox(setGroup, 0x7a4b2a, shift * 0.5, 0.45, -1.35, 5.2, 0.9, 0.9, { roughness: 0.9 });
  addBox(setGroup, 0x3a3f47, 1.9 + shift, 1.25, -1.35, 0.65, 0.4, 0.5, { metalness: 0.3, roughness: 0.5 });
  addBox(setGroup, 0xffe9a8, shift, 3.65, -4.48, 2.4, 0.5, 0.06, {
    emissive: 0xffd54f, emissiveIntensity: 0.35, castShadow: false,
  });
  addBox(setGroup, 0xb9854e, -4.8 + shift, 0.4, 1.8, 0.8, 0.8, 0.8, { roughness: 0.9 });
}

function buildHouse(variant = 0) {
  const shift = ((variant % 3) - 1) * 0.3;
  const tone = (variant + EP_SEED) % 3;
  const walls = [0xf2d9c8, 0xeed6c4, 0xe8cdb8];
  addRoom(0x9f7048, walls[tone]);
  addRug(shift, 0.3, 3.0, 2.0, [0x7a3d43, 0x4a6b8a, 0x7a6b3d][tone]);
  addPlant(-4.8 + shift, -2.8, 0.9);
  addPoster(4.7 - shift, 2.8, -4.45, [0x5fb5e8, 0x7ccf78, 0xf2c94c][tone]);
  addBox(setGroup, 0xd94f4f, -2.1 + shift, 0.85, -2.5, 3.2, 0.8, 1.3, { roughness: 0.95 });
  addBox(setGroup, 0xd94f4f, -2.1 + shift, 1.65, -3.1, 3.2, 0.9, 0.35, { roughness: 0.95 });
  addBox(setGroup, 0xf2c94c, -2.1 + shift, 1.12, -2.35, 3.0, 0.22, 0.8, { roughness: 0.9 });
  addBox(setGroup, 0x5a4030, 1.6 + shift, 0.55, -1.2, 2.1, 0.16, 1.0, { roughness: 0.9 });
  addBox(setGroup, 0x2e3440, 2.6 - shift, 1.0, -4.45, 2.6, 1.5, 0.12, { metalness: 0.3, roughness: 0.4 });
  addBox(setGroup, 0x7ed6ff, 2.6 - shift, 1.0, -4.37, 2.35, 1.28, 0.03, {
    emissive: 0x3b9dca, emissiveIntensity: 0.5, castShadow: false,
  });
  addBox(setGroup, 0xb46a3c, shift, 0.02, 0.4, 4.2, 0.06, 2.4, { roughness: 1 });
  addBox(setGroup, 0x8a5a34, -4.4 + shift, 0.5, 1.6, 0.9, 0.7, 0.9, { roughness: 0.9 });
}

function buildKitchen() {
  addRoom(0xc9b18e, 0xf2e6d8);
  addClock(-4.5, 3.2, -4.45);
  addPlant(4.8, -2.5, 0.8);
  addBox(setGroup, 0xe8e2d8, 0, 0.85, -4.1, 8.0, 1.7, 0.7, { roughness: 0.8 });
  addBox(setGroup, 0x8a5a34, 0, 1.75, -4.1, 8.0, 0.14, 0.85, { roughness: 0.9 });
  addBox(setGroup, 0xb7c4cc, -1.5, 1.82, -4.0, 1.1, 0.08, 0.5, { metalness: 0.5, roughness: 0.35 });
  addBox(setGroup, 0xe8e2d8, 2.9, 1.5, -3.9, 1.4, 3.0, 1.3, { roughness: 0.8 });
  addBox(setGroup, 0xb7c4cc, 2.9, 2.6, -3.2, 1.2, 0.08, 0.1, { metalness: 0.5, roughness: 0.35 });
  addBox(setGroup, 0x8a5a34, -4.3, 2.4, -4.4, 2.2, 1.4, 0.5, { roughness: 0.9 });
  addBox(setGroup, 0x2e3440, -4.3, 2.4, -4.12, 1.9, 1.1, 0.04, {
    emissive: 0x1c1f24, emissiveIntensity: 0.2,
  });
}

function buildBedroom() {
  addRoom(0xb88b62, 0xe8d9d0);
  addRug(1.2, 0.4, 2.6, 1.8, 0x6fa8dc);
  addPoster(-4.7, 2.8, -4.45, 0xf2c94c);
  addPlant(-4.8, -2.6, 0.8);
  addBox(setGroup, 0x8a5a34, 1.6, 0.45, -2.5, 3.2, 0.55, 2.2, { roughness: 0.9 });
  addBox(setGroup, 0xe8eef2, 1.6, 0.82, -2.5, 3.0, 0.28, 2.0, { roughness: 0.95 });
  addBox(setGroup, 0x6fa8dc, 1.6, 0.9, -1.55, 3.0, 0.16, 0.9, { roughness: 0.95 });
  addBox(setGroup, 0x8a5a34, 1.6, 1.05, -3.65, 3.2, 1.3, 0.18, { roughness: 0.9 });
  addBox(setGroup, 0xf4f1e8, 1.2, 1.0, -3.3, 0.8, 0.22, 0.45, { roughness: 0.95 });
  addBox(setGroup, 0x6b4a32, -1.3, 0.55, -3.5, 1.0, 1.0, 0.8, { roughness: 0.9 });
  addSphere(setGroup, 0xffe36b, -1.3, 1.35, -3.5, 0.24, {
    emissive: 0xffd54f, emissiveIntensity: 1.0, castShadow: false,
  });
  addBox(setGroup, 0x9ed8ff, 5.85, 2.6, -0.5, 0.05, 1.8, 2.2, {
    emissive: 0x6bb8e8, emissiveIntensity: 0.35, transparent: true, opacity: 0.75,
  });
}

function buildMarket() {
  addGround(0x7ccf78, 0);
  addBox(setGroup, 0xc9b18e, 0, -0.02, 1.0, 40, 0.08, 8, { roughness: 1 });
  for (const x of [-3.2, 0, 3.2]) {
    addBox(setGroup, 0x9a6338, x, 1.0, -2.4, 2.4, 0.14, 1.3, { roughness: 0.9 });
    addBox(setGroup, 0x7a4b2a, x - 0.9, 0.5, -2.4, 0.12, 1.0, 0.12);
    addBox(setGroup, 0x7a4b2a, x + 0.9, 0.5, -2.4, 0.12, 1.0, 0.12);
    addBox(setGroup, 0xd94f4f, x, 2.05, -2.4, 2.8, 0.12, 1.6, { roughness: 0.9 });
    addBox(setGroup, 0xf2c94c, x, 1.3, -2.35, 1.9, 0.32, 0.9, { roughness: 0.9 });
    for (let i = 0; i < 5; i += 1) {
      addSphere(setGroup, [0xef6c5a, 0x7ccf78, 0xf2c94c, 0xd98ad9, 0x5fb5e8][i],
        x - 0.72 + i * 0.36, 1.52, -2.3, 0.15, { width: 10, height: 8 });
    }
  }
  addTree(-6.5, -1.5, 1.0);
  addTree(6.5, -1.5, 1.1);
  addSun();
  addClouds(4);
}

function buildSchool() {
  addGround(0x7ccf78, 0);
  addBox(setGroup, 0xf0b35a, 0, 3.0, -8.5, 10.0, 6.0, 2.2, { roughness: 0.95 });
  addBox(setGroup, 0x7a4b2a, 0, 6.2, -8.5, 10.4, 0.4, 2.5, { roughness: 0.9 });
  for (let r = 0; r < 3; r += 1) {
    for (let c = 0; c < 5; c += 1) {
      addBox(setGroup, 0xffe9a8, -3.4 + c * 1.7, 1.5 + r * 1.5, -7.36, 0.7, 0.8, 0.06, {
        emissive: 0xffcf5a, emissiveIntensity: 0.2, roughness: 0.6,
      });
    }
  }
  addBox(setGroup, 0x8a5a34, 0, 1.3, -7.3, 1.2, 2.6, 0.1, { roughness: 0.9 });
  addCyl(setGroup, 0x9aa7b4, 4.8, 3.0, -2.0, 0.08, 0.1, 6.0, { metalness: 0.4, roughness: 0.5 });
  addBox(setGroup, 0xd94f4f, 5.5, 5.6, -2.0, 1.4, 0.9, 0.06, { roughness: 0.9 });
  addTree(-5.5, -1.8, 1.0);
  addTree(5.5, -1.2, 0.9);
  addSun();
  addClouds(4);
}

function buildPark() {
  addGround(0x7ccf78, 0);
  addBox(setGroup, 0xc9b18e, 0, -0.02, 2.0, 5.0, 0.08, 14, { roughness: 1 });
  addTree(-3.6, -1.5, 1.2);
  addTree(3.8, -2.2, 1.0);
  addTree(-5.8, -4.0, 0.8);
  addBox(setGroup, 0x8a5a34, -2.6, 0.6, 0.8, 2.2, 0.16, 0.7, { roughness: 0.9 });
  addBox(setGroup, 0x8a5a34, -2.6, 0.3, 0.45, 0.16, 0.6, 0.16);
  addBox(setGroup, 0x8a5a34, -2.6, 0.3, 1.15, 0.16, 0.6, 0.16);
  addBox(setGroup, 0x8a5a34, -3.6, 0.9, 0.8, 0.14, 0.7, 0.7, { roughness: 0.9 });
  addSun();
  addClouds(5);
}

function buildAlley() {
  addGround(0x6f737a, 0);
  addBox(setGroup, 0x8d8f94, -3.2, 2.8, -2.0, 0.4, 5.6, 12, { roughness: 1 });
  addBox(setGroup, 0x7d7f84, 3.2, 2.8, -2.0, 0.4, 5.6, 12, { roughness: 1 });
  addBox(setGroup, 0x6a6c72, 0, 5.7, -2.0, 6.8, 0.25, 12, { roughness: 1 });
  for (const x of [-2.9, 2.9]) {
    addCyl(setGroup, 0x4a4e55, x, 2.8, -3.5, 0.1, 0.1, 5.6, { metalness: 0.4, roughness: 0.5 });
  }
  addBox(setGroup, 0x2e3440, 2.3, 0.5, 0.8, 0.9, 1.0, 0.9, { roughness: 0.8 });
  addBox(setGroup, 0x3f7a4a, 2.3, 1.15, 0.8, 0.95, 0.25, 0.95, { roughness: 0.8 });
  addBox(setGroup, 0xd9c26b, -2.2, 0.35, 1.5, 0.8, 0.7, 0.7, { roughness: 0.8 });
}

function buildSky() {
  addSun();
  addClouds(9);
  for (const x of [-6, -3, 3, 6]) {
    addSphere(setGroup, 0xffffff, x, 0.2, -1.5, 1.0, { roughness: 1 });
    addSphere(setGroup, 0xffffff, x + 0.8, 0.1, -1.2, 0.7, { roughness: 1 });
  }
}

function hexColor(value, fallback) {
  const s = String(value || '').trim();
  return /^#[0-9a-f]{6}$/i.test(s) ? parseInt(s.slice(1), 16) : fallback;
}

function addWorldTree(g, s, color) {
  addCyl(g, 0x8a5a36, 0, 1.25 * s, 0, 0.18 * s, 0.26 * s, 2.5 * s);
  addSphere(g, color || 0x3fa34d, 0, 3.0 * s, 0, 1.05 * s);
  addSphere(g, 0x4fbb5a, -0.55 * s, 2.65 * s, 0.15 * s, 0.7 * s);
  addSphere(g, 0x2f8f42, 0.6 * s, 2.8 * s, -0.15 * s, 0.75 * s);
}

function addWorldLamp(g, s, color) {
  addCyl(g, color || 0x2e3440, 0, 1.9 * s, 0, 0.09 * s, 0.12 * s, 3.8 * s, { metalness: 0.4, roughness: 0.5 });
  addBox(g, color || 0x2e3440, 0, 3.75 * s, 0.25 * s, 0.12 * s, 0.12 * s, 0.6 * s, { metalness: 0.4, roughness: 0.5 });
  addSphere(g, 0xfff2b0, 0, 3.62 * s, 0.52 * s, 0.22 * s, {
    emissive: 0xffd54f, emissiveIntensity: 1.2, castShadow: false,
  });
}

function addWorldBench(g, s, color) {
  const c = color || 0x8a5a34;
  addBox(g, c, 0, 0.55 * s, 0, 1.8 * s, 0.16 * s, 0.6 * s);
  addBox(g, c, 0, 1.05 * s, -0.26 * s, 1.8 * s, 0.55 * s, 0.12 * s);
  for (const x of [-0.65, 0.65]) {
    addBox(g, 0x5a3d28, x * s, 0.28 * s, 0, 0.14 * s, 0.55 * s, 0.5 * s);
  }
}

function addWorldStall(g, s, color) {
  const c = color || 0xd94f4f;
  addBox(g, 0x9a6338, 0, 1.0 * s, 0, 2.4 * s, 0.14 * s, 1.3 * s);
  for (const x of [-0.9, 0.9]) {
    addBox(g, 0x7a4b2a, x * s, 0.5 * s, 0, 0.12 * s, 1.0 * s, 0.12 * s);
  }
  addBox(g, c, 0, 2.05 * s, 0, 2.8 * s, 0.12 * s, 1.6 * s);
  addBox(g, 0xf2c94c, 0, 1.3 * s, 0.05 * s, 1.9 * s, 0.32 * s, 0.9 * s);
  for (let i = 0; i < 5; i += 1) {
    addSphere(g, [0xef6c5a, 0x7ccf78, 0xf2c94c, 0xd98ad9, 0x5fb5e8][i],
      (-0.72 + i * 0.36) * s, 1.52 * s, 0.1 * s, 0.15 * s, { width: 10, height: 8 });
  }
}

function addWorldCrate(g, s, color) {
  const c = color || 0xb9854e;
  addBox(g, c, 0, 0.42 * s, 0, 0.8 * s, 0.8 * s, 0.8 * s);
  addBox(g, 0x7a4b2a, 0, 0.84 * s, 0, 0.86 * s, 0.06 * s, 0.86 * s);
  addBox(g, 0x7a4b2a, 0, 0.42 * s, 0.41 * s, 0.86 * s, 0.06 * s, 0.06 * s);
}

function addWorldBarrel(g, s, color) {
  const c = color || 0x8a5a34;
  addCyl(g, c, 0, 0.55 * s, 0, 0.42 * s, 0.46 * s, 1.1 * s, { segments: 14 });
  for (const y of [0.25, 0.85]) {
    addCyl(g, 0x4a3a2a, 0, y * s, 0, 0.45 * s, 0.45 * s, 0.08 * s, { segments: 14 });
  }
}

function addWorldSign(g, s, color) {
  addCyl(g, 0x6b4a32, 0, 0.9 * s, 0, 0.07 * s, 0.08 * s, 1.8 * s, { segments: 10 });
  addBox(g, color || 0x8a5a34, 0, 1.85 * s, 0, 1.0 * s, 0.5 * s, 0.08 * s);
  addBox(g, 0xffe9a8, 0, 1.85 * s, 0.06 * s, 0.8 * s, 0.32 * s, 0.02 * s, { castShadow: false });
}

function addWorldFence(g, s, color) {
  const c = color || 0xf4f1e8;
  for (const x of [-1.2, -0.4, 0.4, 1.2]) {
    addBox(g, c, x * s, 0.55 * s, 0, 0.1 * s, 1.1 * s, 0.1 * s);
  }
  addBox(g, c, 0, 0.85 * s, 0, 2.7 * s, 0.1 * s, 0.08 * s);
  addBox(g, c, 0, 0.4 * s, 0, 2.7 * s, 0.1 * s, 0.08 * s);
}

function addWorldFlower(g, s, color) {
  addCyl(g, 0xb46a3c, 0, 0.28 * s, 0, 0.2 * s, 0.26 * s, 0.55 * s, { segments: 10 });
  addSphere(g, 0x3fa34d, 0, 0.8 * s, 0, 0.38 * s);
  addSphere(g, color || 0xef6c8a, 0, 1.05 * s, 0, 0.24 * s);
}

function addWorldWell(g, s, color) {
  addCyl(g, color || 0x8d8f94, 0, 0.35 * s, 0, 0.75 * s, 0.85 * s, 0.7 * s, { segments: 16 });
  addCyl(g, 0x2e3440, 0, 0.72 * s, 0, 0.66 * s, 0.66 * s, 0.04 * s, { segments: 16 });
  addCyl(g, 0x8a5a34, -0.55 * s, 1.1 * s, 0, 0.07 * s, 0.07 * s, 1.6 * s);
  addCyl(g, 0x8a5a34, 0.55 * s, 1.1 * s, 0, 0.07 * s, 0.07 * s, 1.6 * s);
  addBox(g, 0x7a4b2a, 0, 1.9 * s, 0, 1.6 * s, 0.12 * s, 0.8 * s);
}

function addWorldBike(g, s, color) {
  for (const x of [-0.45, 0.45]) {
    const wheel = mesh(new THREE.TorusGeometry(0.3 * s, 0.05 * s, 8, 16), 0x2e3440);
    wheel.position.set(x * s, 0.3 * s, 0);
    wheel.rotation.y = Math.PI / 2;
    g.add(wheel);
  }
  addBox(g, color || 0x5fb5e8, 0, 0.55 * s, 0, 0.9 * s, 0.06 * s, 0.06 * s);
  addBox(g, color || 0x5fb5e8, 0.25 * s, 0.42 * s, 0, 0.06 * s, 0.35 * s, 0.06 * s);
}

function addWorldCart(g, s, color) {
  addBox(g, color || 0xc98f52, 0, 0.6 * s, 0, 1.4 * s, 0.55 * s, 0.9 * s);
  for (const x of [-0.45, 0.45]) {
    const wheel = mesh(new THREE.TorusGeometry(0.26 * s, 0.06 * s, 8, 14), 0x3a2b22);
    wheel.position.set(x * s, 0.26 * s, 0.48 * s);
    wheel.rotation.y = Math.PI / 2;
    g.add(wheel);
  }
  addBox(g, 0x7a4b2a, 0, 1.15 * s, 0, 0.08 * s, 0.7 * s, 0.08 * s);
}

function addWorldBoat(g, s, color) {
  addBox(g, color || 0x8a5a34, 0, 0.35 * s, 0, 2.2 * s, 0.35 * s, 0.9 * s);
  addCone(g, color || 0x8a5a34, 0, 0.35 * s, 1.1 * s, 0.45 * s, 0.9 * s, { rx: Math.PI / 2 });
  addBox(g, 0xf4f1e8, 0, 0.6 * s, 0, 1.5 * s, 0.1 * s, 0.55 * s);
}

function addWorldRock(g, s, color) {
  const rock = addSphere(g, color || 0x8d8f94, 0, 0.35 * s, 0, 0.55 * s, { width: 8, height: 6 });
  rock.scale.set(1.3, 0.8, 1.1);
}

function addWorldBush(g, s, color) {
  addSphere(g, color || 0x3fa34d, 0, 0.4 * s, 0, 0.55 * s, { width: 10, height: 8 });
  addSphere(g, 0x4fbb5a, -0.35 * s, 0.32 * s, 0.1 * s, 0.35 * s);
  addSphere(g, 0x2f8f42, 0.35 * s, 0.3 * s, -0.1 * s, 0.32 * s);
}

function addWorldUmbrella(g, s, color) {
  addCyl(g, 0x6b4a32, 0, 0.8 * s, 0, 0.05 * s, 0.05 * s, 1.6 * s);
  addCone(g, color || 0xef6c5a, 0, 1.75 * s, 0, 1.0 * s, 0.5 * s, { segments: 14 });
}

function addWorldTable(g, s, color) {
  const c = color || 0xc98f52;
  addBox(g, c, 0, 0.85 * s, 0, 1.4 * s, 0.12 * s, 0.8 * s);
  for (const x of [-0.5, 0.5]) {
    addBox(g, 0x7a4b2a, x * s, 0.4 * s, 0, 0.1 * s, 0.8 * s, 0.1 * s);
  }
}

function addWorldChair(g, s, color) {
  const c = color || 0xc98f52;
  addBox(g, c, 0, 0.5 * s, 0, 0.55 * s, 0.1 * s, 0.55 * s);
  addBox(g, c, 0, 0.85 * s, -0.24 * s, 0.55 * s, 0.55 * s, 0.08 * s);
  for (const x of [-0.2, 0.2]) {
    addBox(g, 0x7a4b2a, x * s, 0.25 * s, 0, 0.08 * s, 0.5 * s, 0.08 * s);
  }
}

function addWorldFlag(g, s, color) {
  addCyl(g, 0x6b4a32, 0, 1.1 * s, 0, 0.04 * s, 0.05 * s, 2.2 * s);
  addBox(g, color || 0xd94f4f, 0.35 * s, 1.8 * s, 0, 0.7 * s, 0.45 * s, 0.04 * s);
}

function addWorldProp(p) {
  const g = new THREE.Group();
  g.position.set(Number(p.x) || 0, 0, Number(p.z) || 0);
  g.rotation.y = THREE.MathUtils.degToRad(Number(p.rotation) || 0);
  setGroup.add(g);
  const s = Math.max(0.6, Math.min(1.6, Number(p.scale) || 1));
  const c = hexColor(p.color, null);
  const asset = String(p.asset || '');
  if (asset === 'tree') addWorldTree(g, s, c);
  else if (asset === 'lamp') addWorldLamp(g, s, c);
  else if (asset === 'bench') addWorldBench(g, s, c);
  else if (asset === 'stall') addWorldStall(g, s, c);
  else if (asset === 'crate') addWorldCrate(g, s, c);
  else if (asset === 'barrel') addWorldBarrel(g, s, c);
  else if (asset === 'sign') addWorldSign(g, s, c);
  else if (asset === 'fence') addWorldFence(g, s, c);
  else if (asset === 'flower') addWorldFlower(g, s, c);
  else if (asset === 'well') addWorldWell(g, s, c);
  else if (asset === 'bike') addWorldBike(g, s, c);
  else if (asset === 'cart') addWorldCart(g, s, c);
  else if (asset === 'boat') addWorldBoat(g, s, c);
  else if (asset === 'rock') addWorldRock(g, s, c);
  else if (asset === 'bush') addWorldBush(g, s, c);
  else if (asset === 'umbrella') addWorldUmbrella(g, s, c);
  else if (asset === 'table') addWorldTable(g, s, c);
  else if (asset === 'chair') addWorldChair(g, s, c);
  else if (asset === 'flag') addWorldFlag(g, s, c);
}

function addMoon() {
  addSphere(setGroup, 0xf4f1e8, -7.0, 8.4, -14, 1.1, {
    emissive: 0xdfe9ff, emissiveIntensity: 0.9, castShadow: false, roughness: 1,
  });
}

function addStars() {
  for (let i = 0; i < 26; i += 1) {
    const x = -10 + (i * 7.3) % 20;
    const y = 5.5 + (i * 3.7) % 5;
    addSphere(setGroup, 0xffffff, x, y, -15, 0.045, {
      emissive: 0xffffff, emissiveIntensity: 1.2, castShadow: false,
    });
  }
}

function addRain() {
  const pos = [];
  // Deterministic Lehmer generator: the same job must render the same rain on
  // every scene rebuild, and twice in a row, or the drops flicker between cuts.
  let seed = 20260208 % 2147483647;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  for (let i = 0; i < 90; i += 1) {
    const x = -8 + rand() * 16;
    const y = rand() * 10;
    const z = -7 + rand() * 10;
    pos.push(x, y, z, x - 0.04, y - 0.65, z);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  rainGroup = new THREE.LineSegments(
    geo,
    new THREE.LineBasicMaterial({ color: 0x9fd8ff, transparent: true, opacity: 0.55 }),
  );
  setGroup.add(rainGroup);
}

function addWorldSky() {
  if (WORLD.time_of_day === 'night') {
    addMoon();
    addStars();
  } else {
    addSun();
  }
  const clouds = WORLD.weather === 'cloudy' || WORLD.weather === 'rain' ? 9 : 4;
  addClouds(clouds);
  if (WORLD.weather === 'rain') addRain();
}

function applyWorldAtmosphere(outdoor = true, sceneIndex = 0) {
  if (!WORLD) return;
  const sky = hexColor(WORLD.sky_color, 0x8fd3ff);
  scene.background = new THREE.Color(sky);
  scene.fog = outdoor
    ? new THREE.Fog(sky, WORLD.weather === 'fog' ? 10 : 18, WORLD.weather === 'fog' ? 30 : 42)
    : null;

  let sunColor = 0xffdfa8;
  let sunI = 3.0;
  let hemiI = 1.15;
  let ambI = 0.26;
  let rimColor = 0x9ecbff;
  let rimI = 1.45;
  let fillI = 0.22;
  const tod = WORLD.time_of_day;
  if (tod === 'sunset') {
    sunColor = 0xffa45c; sunI = 2.4; hemiI = 0.95; ambI = 0.24;
    rimColor = 0xff9ecb; rimI = 1.3; fillI = 0.18;
  } else if (tod === 'night') {
    sunColor = 0x8fb7ff; sunI = 0.7; hemiI = 0.6; ambI = 0.2;
    rimColor = 0x6b8cff; rimI = 1.0; fillI = 0.16;
  } else if (tod === 'dawn') {
    sunColor = 0xffd0b0; sunI = 2.1; hemiI = 1.0; ambI = 0.24;
    rimColor = 0x9ecbff; rimI = 1.35; fillI = 0.2;
  }
  if (WORLD.weather === 'cloudy' || WORLD.weather === 'rain') {
    sunI *= 0.55;
    hemiI *= 1.1;
    ambI += 0.05;
  }
  sunLight.color.setHex(sunColor);
  sunLight.intensity = sunI;
  hemiLight.intensity = hemiI;
  hemiLight.color.setHex(0xfff1dd);
  hemiLight.groundColor.setHex(tod === 'night' ? 0x2a3550 : 0x4d6b4a);
  ambientLight.intensity = ambI;
  rimLight.color.setHex(rimColor);
  rimLight.intensity = rimI;
  fillLight.intensity = fillI;

  // Same backdrop, different light: when an episode returns to a setting it
  // already used, the sun drifts a few degrees and the exposure breathes, so
  // two scenes never render as the identical stage. Deterministic in the
  // scene index - no Math.random anywhere in the render path.
  const drift = ((sceneIndex * 37) % 11) / 11;
  sunLight.position.set(4.5 + drift * 3.0, 10 - drift * 1.6, 6.5 - drift * 2.2);
  renderer.toneMappingExposure = 1.28 + (drift - 0.5) * 0.08;
}

function addIndoorWorldProps() {
  const allowed = new Set(['crate', 'barrel', 'flower', 'table', 'chair', 'sign', 'lamp', 'bush', 'flag']);
  for (const p of (WORLD.props || []).filter((x) => allowed.has(x.asset)).slice(0, 4)) {
    addWorldProp(p);
  }
}

function buildWorld() {
  const w = WORLD;
  addGround(hexColor(w.ground_color, 0x7ccf78), 0);
  if (w.road) {
    addRoad();
  } else {
    addBox(setGroup, 0xc9b18e, 0, -0.02, 2.0, 40, 0.08, 5.0, { roughness: 1 });
  }
  for (const b of w.buildings || []) {
    addBuilding(
      Number(b.x) || 0, Number(b.z) || -8,
      Number(b.width) || 2.5, Number(b.height) || 5, Number(b.depth) || 2,
      hexColor(b.color, 0xf0b35a), hexColor(b.roof, 0x7a4b2a),
    );
  }
  for (const p of w.props || []) addWorldProp(p);
  addWorldSky();
}

function buildSet(setting, sceneIndex = 0) {
  clearGroup(setGroup);
  clearGroup(charGroup);
  clearGroup(propGroup);
  currentProp = null;
  rainGroup = null;
  currentSetIsWorld = false;
  const use = (settingUses.get(setting) || 0) + 1;
  settingUses.set(setting, use);
  const outdoor = ['town_street', 'market', 'school', 'park', 'alley', 'sky'].includes(setting);
  if (WORLD) {
    applyWorldAtmosphere(outdoor, sceneIndex);
    if (!outdoor) scene.background = new THREE.Color(BG[setting] ?? 0xd9c9a3);
  } else {
    const bg = BG[setting] ?? BG.town_street;
    scene.background = new THREE.Color(bg);
    scene.fog = outdoor ? new THREE.Fog(bg, 18, 42) : null;
  }
  // One generated district for the opening street; later outdoor beats use
  // distinct built-in locations so every scene does not reuse the same map.
  if (WORLD && setting === 'town_street' && use === 1) {
    buildWorld();
    currentSetIsWorld = true;
    setGroup.rotation.y = 0;
    return;
  }
  if (setting === 'classroom') buildClassroom();
  else if (setting === 'shop') buildShop(use);
  else if (setting === 'house') buildHouse(use);
  else if (setting === 'kitchen') buildKitchen();
  else if (setting === 'bedroom') buildBedroom();
  else if (setting === 'market') buildMarket();
  else if (setting === 'school') buildSchool();
  else if (setting === 'park') buildPark();
  else if (setting === 'alley') buildAlley();
  else if (setting === 'sky') buildSky();
  else buildTownStreet();
  if (outdoor) {
    setGroup.rotation.y = use % 2 === 0 ? 0.14 : -0.1;
  }
  if (WORLD && ['shop', 'house', 'kitchen', 'bedroom', 'classroom'].includes(setting)) {
    addIndoorWorldProps();
  }
}

function normName(name) {
  const n = String(name || '').toLowerCase().normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim();
  if (CAST[n]) return n;
  if (n.includes('ba tu')) return 'batu';
  if (n.includes('co hanh') || n === 'co') return 'co';
  if (n.includes('hung')) return 'hung';
  if (n.includes('ti') && !n.includes('mit')) return 'ti';
  return 'mit';
}

function makeArm(side, shirt, skin) {
  const pivot = new THREE.Group();
  pivot.position.set(side * (ROBLOX ? 0.7 : 0.63), 1.72, 0);
  if (ROBLOX) {
    addBox(pivot, shirt, 0, -0.36, 0, 0.28, 0.72, 0.3, { roughness: 0.52 });
    addBox(pivot, skin, 0, -0.78, 0, 0.3, 0.18, 0.32, { roughness: 0.52 });
    pivot.rotation.z = side * 0.06;
    return pivot;
  }
  const arm = addBox(pivot, shirt, 0, -0.3, 0, 0.32, 0.6, 0.32, { roughness: 0.9 });
  arm.castShadow = true;
  addOutline(arm, 1.07);
  const hand = addBox(pivot, skin, 0, -0.64, 0, 0.28, 0.26, 0.28, { roughness: 0.9 });
  hand.castShadow = true;
  addOutline(hand, 1.08);
  pivot.rotation.z = side * 0.12;
  return pivot;
}

// Worn, not staged: the watch hangs off the speaking character's arm pivot so
// it follows every pose instead of sitting on the floor like a floor prop.
function makeWatch(pivot) {
  addBox(pivot, 0x2f2a26, 0, -0.47, 0, 0.36, 0.14, 0.36, { roughness: 0.9 });
  const face = addBox(pivot, 0xe8eef2, 0, -0.47, 0.2, 0.26, 0.24, 0.06, {
    roughness: 0.4, metalness: 0.1,
  });
  addOutline(face, 1.06);
  addBox(pivot, 0x2f6b8f, 0, -0.47, 0.235, 0.15, 0.14, 0.02, {
    emissive: 0x2f6b8f, emissiveIntensity: 0.6, castShadow: false,
  });
  return face;
}

function makeLeg(side, pants, shoe) {
  const pivot = new THREE.Group();
  pivot.position.set(side * (ROBLOX ? 0.22 : 0.26), ROBLOX ? 1.02 : 0.94, 0);
  if (ROBLOX) {
    addBox(pivot, pants, 0, -0.42, 0, 0.34, 0.78, 0.36, { roughness: 0.52 });
    addBox(pivot, shoe, 0, -0.86, 0.12, 0.36, 0.18, 0.56, { roughness: 0.52 });
    return pivot;
  }
  const leg = addBox(pivot, pants, 0, -0.36, 0, 0.34, 0.68, 0.34, { roughness: 0.9 });
  addOutline(leg, 1.07);
  const foot = addBox(pivot, shoe, 0, -0.74, 0.1, 0.36, 0.2, 0.5, { roughness: 0.8 });
  foot.castShadow = true;
  addOutline(foot, 1.06);
  return pivot;
}

function makeHair(head, c) {
  const style = c.style || 'short';
  if (style === 'bun') {
    addBox(head, c.hair, 0, 0.74, -0.04, 0.52, 0.5, 0.52, { roughness: 0.95 });
    addBox(head, c.hair, 0, 0.62, 0.0, 0.26, 0.24, 0.26, { roughness: 0.95 });
  } else if (style === 'spiky') {
    for (let i = 0; i < 5; i += 1) {
      addCone(head, c.hair, -0.45 + i * 0.22, 0.58 + (i % 2) * 0.08, 0.02, 0.13, 0.34, {
        segments: 8, rz: (i - 2) * 0.18,
      });
    }
  } else if (style === 'long') {
    addBox(head, c.hair, 0, -0.22, -0.36, 1.0, 1.15, 0.26, { roughness: 0.9 });
    addBox(head, c.hair, -0.58, -0.1, 0.02, 0.18, 0.9, 0.35, { roughness: 0.9 });
    addBox(head, c.hair, 0.58, -0.1, 0.02, 0.18, 0.9, 0.35, { roughness: 0.9 });
  } else if (style === 'bowl') {
    addBox(head, c.hair, 0, 0.38, 0.42, 1.08, 0.2, 0.38, { roughness: 0.9 });
    addBox(head, c.hair, 0, 0.3, 0.62, 0.95, 0.1, 0.14, { roughness: 0.9 });
    addBox(head, c.hair, -0.62, 0.18, 0.02, 0.14, 0.34, 0.3, { roughness: 0.9 });
    addBox(head, c.hair, 0.62, 0.18, 0.02, 0.14, 0.34, 0.3, { roughness: 0.9 });
  } else {
    addBox(head, c.hair, 0, -0.08, -0.36, 0.95, 0.75, 0.24, { roughness: 0.9 });
    addBox(head, c.hair, -0.62, 0.0, 0.04, 0.16, 0.52, 0.38, { roughness: 0.9 });
    addBox(head, c.hair, 0.62, 0.0, 0.04, 0.16, 0.52, 0.38, { roughness: 0.9 });
  }
}

function makeCharacter(key, role, prop) {
  const c = CAST[key] || CAST.mit;
  const root = new THREE.Group();
  root.userData = { key, role };

  const body = mesh(
    ROBLOX ? new THREE.BoxGeometry(1.0, 1.15, 0.6) : new THREE.BoxGeometry(1.12, 0.9, 0.68),
    c.shirt,
  );
  body.position.y = ROBLOX ? 1.4 : 1.42;
  body.castShadow = true;
  addOutline(body, 1.045);
  root.add(body);

  if (ROBLOX) {
    addBox(root, c.skin, 0, 1.94, 0, 0.34, 0.18, 0.34, { roughness: 0.52 });
  } else {
    const neck = addCyl(root, c.skin, 0, 1.92, 0, 0.18, 0.2, 0.24, { segments: 10 });
    neck.castShadow = true;
    addBox(root, c.shirt, 0, 1.96, 0.03, 0.5, 0.09, 0.38, { roughness: 0.9 });
  }

  const head = new THREE.Group();
  head.position.set(0, 2.56, 0);
  root.add(head);
  const skull = ROBLOX
    ? addBox(head, c.skin, 0, 0, 0, 1.3, 1.15, 1.1, { roughness: 0.52 })
    : addBox(head, c.skin, 0, 0, 0, 1.34, 1.38, 1.26, { roughness: 0.9 });
  skull.castShadow = true;
  addOutline(skull, 1.04);
  // Oversized head: widened and heightened, depth left alone so the eye, brow
  // and mouth planes still sit proud of the face.
  head.scale.set(1.1, 1.1, 1);
  if (!ROBLOX) {
    for (const sx of [-0.7, 0.7]) {
      addBox(head, c.skin, sx, -0.02, 0, 0.16, 0.3, 0.22, { roughness: 0.9 });
    }
  }

  const hairCap = mesh(
    ROBLOX
      ? new THREE.BoxGeometry(1.34, 0.26, 1.14)
      : new THREE.BoxGeometry(1.42, 0.2, 1.34),
    c.hair, { roughness: 0.95 },
  );
  hairCap.position.y = ROBLOX ? 0.53 : 0.7;
  hairCap.castShadow = true;
  addOutline(hairCap, 1.03);
  makeHair(head, c);

  const eyes = [];
  const pupils = [];
  for (const sx of [-0.24, 0.24]) {
    const white = ROBLOX
      ? addBox(head, 0xffffff, sx, 0.06, 0.58, 0.24, 0.24, 0.04, { castShadow: false })
      : addSphere(head, 0xffffff, sx, 0.06, 0.62, 0.17, { width: 14, height: 10 });
    white.castShadow = false;
    const pupil = ROBLOX
      ? addBox(head, 0x17110d, sx, 0.06, 0.61, 0.11, 0.13, 0.035, { castShadow: false })
      : addSphere(head, 0x17110d, sx, 0.06, 0.76, 0.075, { width: 10, height: 8 });
    pupil.castShadow = false;
    if (!ROBLOX) {
      const shine = addSphere(head, 0xffffff, sx + 0.02, 0.1, 0.82, 0.026, {
        width: 8, height: 6, castShadow: false,
      });
      shine.castShadow = false;
    }
    eyes.push(white);
    pupils.push(pupil);
  }

  const brows = [];
  for (const sx of [-0.24, 0.24]) {
    const brow = addBox(head, c.hair, sx, 0.25, ROBLOX ? 0.6 : 0.78, 0.28, 0.055, 0.05, { castShadow: false });
    brows.push(brow);
  }

  const mouth = addBox(head, 0x5a1717, 0, -0.26, ROBLOX ? 0.6 : 0.69, 0.25, 0.08, 0.04, { castShadow: false });
  if (!ROBLOX) {
    const nose = addCone(head, c.skin, 0, -0.1, 0.73, 0.075, 0.2, {
      rx: Math.PI / 2, segments: 8, castShadow: false,
    });
    nose.rotation.x = Math.PI / 2;
  }

  const tears = new THREE.Group();
  for (const sx of [-0.24, 0.24]) {
    addSphere(tears, 0x7ed6ff, sx, -0.2, 0.63, 0.06, { width: 8, height: 6, castShadow: false });
  }
  tears.visible = false;
  head.add(tears);
  const sweat = addSphere(head, 0x7ed6ff, 0.62, 0.25, 0.48, 0.075, {
    width: 8, height: 6, castShadow: false,
  });
  sweat.visible = false;

  if (c.accessory === 'glasses') {
    for (const sx of [-0.24, 0.24]) {
      const ring = mesh(new THREE.TorusGeometry(0.2, 0.025, 8, 18), 0x1b1b1b, {
        roughness: 0.5, metalness: 0.2, castShadow: false,
      });
      ring.position.set(sx, 0.06, 0.76);
      head.add(ring);
    }
    addBox(head, 0x1b1b1b, 0, 0.08, 0.76, 0.18, 0.035, 0.035, { castShadow: false });
  }

  if (c.accessory === 'chain') {
    const chain = mesh(new THREE.TorusGeometry(0.32, 0.035, 8, 24), 0xffd34d, {
      metalness: 0.55, roughness: 0.35, castShadow: false,
    });
    chain.position.set(0, 1.83, 0);
    chain.rotation.x = Math.PI / 2;
    root.add(chain);
    addSphere(root, 0xffd34d, 0, 1.6, 0.22, 0.09, {
      metalness: 0.55, roughness: 0.35, castShadow: false,
    });
  }

  const armL = makeArm(-1, c.shirt, c.skin);
  const armR = makeArm(1, c.shirt, c.skin);
  const legL = makeLeg(-1, c.pants, c.shoe);
  const legR = makeLeg(1, c.pants, c.shoe);
  root.add(armL, armR, legL, legR);
  if (prop === 'watch' && role === 'speaker') makeWatch(armR);

  root.userData.parts = {
    head, eyes, pupils, brows, mouth, tears, sweat, armL, armR, legL, legR, body,
  };
  return root;
}

function addCharacters(s, speakerKey, otherKey) {
  const speaker = makeCharacter(speakerKey, 'speaker', s.prop);
  speaker.position.set(0.6, 0, 0.1);
  charGroup.add(speaker);
  if (otherKey && s.shot === 'two_shot') {
    const other = makeCharacter(otherKey, 'other', s.prop);
    other.position.set(-1.25, 0, 0.05);
    other.rotation.y = 0.55;
    charGroup.add(other);
  }
}

function setExpression(parts, expr) {
  const e = expr || 'neutral';
  let eyeX = 1, eyeY = 1, browL = 0, browR = 0, mouthX = 1, mouthY = 1, headTilt = 0;
  if (e === 'happy') { eyeY = 0.62; mouthX = 1.45; mouthY = 0.7; }
  else if (e === 'sad') { eyeY = 0.8; browL = -0.28; browR = 0.28; mouthX = 0.8; mouthY = 0.7; headTilt = 0.05; }
  else if (e === 'angry') { browL = 0.35; browR = -0.35; mouthX = 0.75; mouthY = 0.55; headTilt = -0.04; }
  else if (e === 'shock') { eyeX = 1.18; eyeY = 1.3; mouthX = 0.8; mouthY = 1.7; }
  else if (e === 'smug') { eyeY = 0.65; browL = -0.12; browR = 0.25; mouthX = 1.2; mouthY = 0.6; headTilt = 0.06; }
  else if (e === 'cry') { eyeY = 0.72; browL = -0.3; browR = 0.3; mouthX = 0.9; mouthY = 0.9; }
  else if (e === 'laugh') { eyeY = 0.16; mouthX = 1.35; mouthY = 1.55; }
  else if (e === 'confused') { browL = -0.3; browR = 0.1; mouthX = 0.7; mouthY = 0.6; headTilt = 0.08; }
  else if (e === 'scared') { eyeX = 1.16; eyeY = 1.3; mouthX = 0.75; mouthY = 1.25; }
  else if (e === 'tired') { eyeY = 0.5; mouthX = 0.75; mouthY = 0.6; headTilt = 0.06; }
  else if (e === 'thinking') { eyeY = 0.9; browL = -0.18; browR = 0.12; mouthX = 0.55; mouthY = 0.55; headTilt = 0.05; }

  for (const eye of parts.eyes) eye.scale.set(eyeX, eyeY, 1);
  for (const pupil of parts.pupils) pupil.scale.set(1, Math.min(eyeY + 0.15, 1.25), 1);
  if (parts.brows[0]) parts.brows[0].rotation.z = browL;
  if (parts.brows[1]) parts.brows[1].rotation.z = browR;
  parts.mouth.scale.set(mouthX, mouthY, 1);
  parts.mouth.position.y = -0.26 - (mouthY - 1) * 0.03;
  parts.head.rotation.z = headTilt;
  parts.tears.visible = e === 'cry';
  parts.sweat.visible = e === 'scared' || e === 'tired';
}

function setPose(parts, pose, t) {
  const swing = Math.sin(t * 9.5);
  const { armL, armR, legL, legR } = parts;
  armL.rotation.set(0, 0, -0.12);
  armR.rotation.set(0, 0, 0.12);
  legL.rotation.set(0, 0, 0);
  legR.rotation.set(0, 0, 0);

  if (pose === 'point') {
    armR.rotation.x = -1.35;
    armR.rotation.z = 0.18;
  } else if (pose === 'run') {
    armL.rotation.x = swing * 0.9;
    armR.rotation.x = -swing * 0.9;
    legL.rotation.x = -swing * 0.65;
    legR.rotation.x = swing * 0.65;
  } else if (pose === 'hold') {
    armL.rotation.x = -1.1;
    armR.rotation.x = -1.1;
    armL.rotation.z = -0.2;
    armR.rotation.z = 0.2;
  } else if (pose === 'eat') {
    armR.rotation.x = -1.0;
    armR.rotation.z = 0.45;
    parts.head.rotation.z += 0.06;
  } else if (pose === 'sleep') {
    parts.head.rotation.z = 0.24;
    armL.rotation.z = -0.3;
    armR.rotation.z = 0.3;
  } else if (pose === 'shrug') {
    armL.rotation.z = -1.3;
    armR.rotation.z = 1.3;
    armL.rotation.x = -0.15;
    armR.rotation.x = -0.15;
  } else if (pose === 'facepalm') {
    armR.rotation.x = -1.55;
    armR.rotation.z = 0.8;
    parts.head.rotation.z = 0.08;
  } else if (pose === 'celebrate') {
    armL.rotation.z = -2.35;
    armR.rotation.z = 2.35;
    armL.rotation.x = -0.15;
    armR.rotation.x = -0.15;
  } else {
    armL.rotation.x = Math.sin(t * 1.8) * 0.035;
    armR.rotation.x = -Math.sin(t * 1.8) * 0.035;
  }
}

function addProp(key, s) {
  if (key === 'watch') return; // worn by the speaking character, not a floor prop
  const group = new THREE.Group();
  currentPropBaseY = 0;
  let x = 1.75;
  let z = 0.75;
  if (s.shot === 'close') { x = 1.2; z = 1.0; }
  if (s.shot === 'wide') { x = 2.1; z = 0.6; }
  group.position.set(x, 0, z);

  if (key === 'banh_mi') {
    const bread = addCyl(group, 0xe0a35a, 0, 0.32, 0, 0.2, 0.2, 0.9, {
      segments: 14, rz: Math.PI / 2,
    });
    bread.rotation.z = Math.PI / 2;
    addBox(group, 0x8a4b2a, 0, 0.34, 0.2, 0.55, 0.06, 0.03, { castShadow: false });
    currentPropBaseY = 0.32;
  } else if (key === 'phone') {
    addBox(group, 0x22262c, 0, 0.42, 0, 0.32, 0.6, 0.06, { metalness: 0.3, roughness: 0.4 });
    addBox(group, 0x63c7ff, 0, 0.42, 0.04, 0.26, 0.5, 0.02, {
      emissive: 0x2f9ed6, emissiveIntensity: 0.7, castShadow: false,
    });
    currentPropBaseY = 0.42;
  } else if (key === 'money') {
    for (let i = 0; i < 4; i += 1) {
      addBox(group, 0x5cbb6a, 0, 0.08 + i * 0.08, 0, 0.8, 0.06, 0.42, {
        roughness: 0.8, emissive: 0x2f7a3a, emissiveIntensity: 0.15,
      });
    }
    currentPropBaseY = 0.2;
  } else if (key === 'bowl') {
    addCyl(group, 0xe8eef2, 0, 0.3, 0, 0.34, 0.22, 0.32, { segments: 16 });
    addCyl(group, 0xd9772a, 0, 0.4, 0, 0.3, 0.3, 0.04, { segments: 16 });
    addSphere(group, 0xf2c94c, 0, 0.44, 0, 0.16, { width: 12, height: 8 });
    currentPropBaseY = 0.3;
  } else if (key === 'bed') {
    addBox(group, 0x8a5a34, 0, 0.4, 0, 1.8, 0.5, 2.0, { roughness: 0.9 });
    addBox(group, 0xf4f1e8, 0, 0.72, 0, 1.65, 0.22, 1.8, { roughness: 0.95 });
    addBox(group, 0x6fa8dc, 0, 0.82, 0.4, 1.65, 0.14, 0.9, { roughness: 0.95 });
    currentPropBaseY = 0.4;
  } else if (key === 'sign') {
    addCyl(group, 0x6b4a32, 0, 0.9, 0, 0.07, 0.08, 1.8, { segments: 10 });
    addBox(group, 0x8a5a34, 0, 1.85, 0, 1.0, 0.5, 0.08, { roughness: 0.9 });
    addBox(group, 0xffe9a8, 0, 1.85, 0.06, 0.8, 0.32, 0.02, { castShadow: false });
    currentPropBaseY = 0;
  } else if (key === 'book') {
    addBox(group, 0x4f7fc7, 0, 0.2, 0, 0.7, 0.1, 0.9, { roughness: 0.8 });
    addBox(group, 0xf4f1e8, 0, 0.26, 0, 0.64, 0.04, 0.84, { castShadow: false });
    currentPropBaseY = 0.2;
  } else if (key === 'ball') {
    addSphere(group, 0xef6c5a, 0, 0.35, 0, 0.34, { width: 18, height: 12 });
    addBox(group, 0xffffff, 0, 0.35, 0.34, 0.2, 0.08, 0.02, { castShadow: false });
    currentPropBaseY = 0.35;
  } else if (key === 'cake') {
    addCyl(group, 0xf2b6c1, 0, 0.25, 0, 0.38, 0.38, 0.35, { segments: 18 });
    addCyl(group, 0xfff4d0, 0, 0.44, 0, 0.34, 0.34, 0.05, { segments: 18 });
    addCyl(group, 0xef6c5a, 0, 0.6, 0, 0.04, 0.04, 0.3, { segments: 8 });
    addSphere(group, 0xffd54f, 0, 0.78, 0, 0.06, { emissive: 0xffb300, emissiveIntensity: 1.2, castShadow: false });
    currentPropBaseY = 0.25;
  } else if (key === 'coffee') {
    addCyl(group, 0xf4f1e8, 0, 0.28, 0, 0.25, 0.2, 0.5, { segments: 16 });
    addCyl(group, 0x5a3a22, 0, 0.42, 0, 0.22, 0.22, 0.04, { segments: 16 });
    const handle = mesh(new THREE.TorusGeometry(0.18, 0.04, 8, 16), 0xf4f1e8, { castShadow: false });
    handle.position.set(0.27, 0.3, 0);
    handle.rotation.y = Math.PI / 2;
    group.add(handle);
    currentPropBaseY = 0.28;
  } else if (key === 'mirror') {
    addBox(group, 0x8a5a34, 0, 0.85, 0, 1.0, 1.7, 0.12, { roughness: 0.9 });
    addBox(group, 0xbfe9ff, 0, 0.85, 0.08, 0.82, 1.5, 0.04, {
      metalness: 0.7, roughness: 0.15, emissive: 0x6bb8e8, emissiveIntensity: 0.2,
    });
    currentPropBaseY = 0;
  } else if (key === 'clock') {
    addCyl(group, 0xf4f1e8, 0, 0.65, 0, 0.42, 0.42, 0.16, { segments: 20, rx: Math.PI / 2 });
    addCyl(group, 0x22262c, 0, 0.65, 0.1, 0.03, 0.03, 0.3, { segments: 8, rz: 0.5 });
    addCyl(group, 0x22262c, 0, 0.65, 0.1, 0.03, 0.03, 0.2, { segments: 8, rz: -1.2 });
    currentPropBaseY = 0;
  } else {
    return;
  }
  group.position.y = currentPropBaseY;
  group.userData.baseY = currentPropBaseY;
  propGroup.add(group);
  currentProp = group;
}

function episodeSeed() {
  let seed = 0;
  for (const ch of String(OVERLAY.title || '')) seed = (seed * 31 + ch.charCodeAt(0)) >>> 0;
  return seed;
}

const EP_SEED = episodeSeed();

function buildScene(index) {
  const s = SCENES[index];
  currentScene = index;
  camFollowInit = false;
  speakerX = 0;
  buildSet(s.setting, index);
  const speaker = normName(s.speaker);
  const other = s.other ? normName(s.other) : '';
  if (s.shot !== 'pov') addCharacters(s, speaker, other);
  addProp(s.prop, s);
  document.getElementById('location').textContent = currentSetIsWorld
    ? (WORLD.name || s.label || '')
    : (s.label || '');
  document.getElementById('watermark').textContent = OVERLAY.watermark || '';
  document.getElementById('watermark').style.display = OVERLAY.watermark ? 'block' : 'none';
  document.getElementById('hook').textContent = OVERLAY.hook || '';
  document.getElementById('hook').style.display = OVERLAY.drawHook && OVERLAY.hook ? 'block' : 'none';
  document.getElementById('title').textContent = OVERLAY.title || '';
  document.getElementById('title').style.display = OVERLAY.title ? 'block' : 'none';
}

function locate(t) {
  let acc = 0;
  for (let i = 0; i < DUR.length; i += 1) {
    if (t < acc + DUR[i] || i === DUR.length - 1) {
      return { index: i, local: Math.max(0, t - acc), duration: DUR[i] };
    }
    acc += DUR[i];
  }
  return { index: 0, local: 0, duration: DUR[0] };
}

function updateCamera(s, local, p, t) {
  // Closer framing with the lens barely below the eyeline: characters fill a
  // 9:16 frame and read as toys on a table rather than distant figures.
  const shots = WORLD ? {
    wide: { z: 10.6, y: 2.6, ty: 2.55 },
    medium: { z: 8.0, y: 2.4, ty: 2.62 },
    close: { z: 6.1, y: 2.3, ty: 2.7 },
    two_shot: { z: 8.0, y: 2.5, ty: 2.35 },
    pov: { z: 4.6, y: 1.9, ty: 1.75 },
  } : {
    wide: { z: 9.0, y: 2.6, ty: 2.5 },
    medium: { z: 6.8, y: 2.45, ty: 2.6 },
    close: { z: 6.4, y: 2.3, ty: 2.65 },
    two_shot: { z: 8.4, y: 2.5, ty: 2.3 },
    pov: { z: 4.2, y: 1.8, ty: 1.7 },
  };
  const b = shots[s.shot] || shots.medium;
  let x = 0;
  let y = b.y;
  let z = b.z;
  let tx = 0;
  let ty = b.ty;
  const jitter = ((currentScene * 7 + EP_SEED) % 5) - 2;
  x += jitter * 0.08;
  z += ((currentScene % 3) - 1) * 0.08;
  tx += jitter * 0.025;
  if (s.camera === 'zoom_in') z -= 0.95 * p;
  else if (s.camera === 'zoom_out') z += 0.95 * p;
  else if (s.camera === 'pan_left') { x = 0.85 * p; tx = -0.25 * p; }
  else if (s.camera === 'pan_right') { x = -0.85 * p; tx = 0.25 * p; }
  else if (s.camera === 'shake') {
    x = Math.sin(t * 25) * 0.07;
    y += Math.cos(t * 19) * 0.05;
  } else {
    z += Math.sin(t * 0.8) * 0.035;
    x += Math.sin(t * 0.7) * 0.012;
    y += Math.sin(t * 1.1 + 1) * 0.008;
  }
  // Follow the speaking character: the aim point takes the whole offset, the
  // camera body only part of it, so the actor stays centred without the frame
  // swinging like a handheld. Smoothed per frame, deterministic.
  const follow = s.shot === 'two_shot' ? 0.35 : 0.55;
  const targetX = speakerX * follow;
  if (!camFollowInit) {
    camFollowX = targetX;
    camFollowInit = true;
  } else {
    camFollowX += (targetX - camFollowX) * 0.22;
  }
  x += camFollowX * 0.6;
  tx += camFollowX;

  camera.position.set(x, y, z);
  camera.lookAt(tx, ty, 0);
}

// Stage marks per shot: the speaker enters from one side and settles on the
// speaking mark, the partner drifts to a listening mark further out. Travel
// shrinks as the shot tightens so nobody walks out of frame, and the two marks
// stay far enough apart that the bodies never overlap.
function stageMarks(s) {
  const shot = s.shot;
  const speakX = shot === 'close' ? 0.34 : 0.62;
  const travel = shot === 'wide' ? 1.5 : shot === 'two_shot' ? 1.0 : shot === 'close' ? 0.75 : 1.1;
  const otherX = shot === 'wide' ? -1.62 : -1.08;
  const otherTravel = shot === 'wide' ? 0.7 : 0.55;
  return { speakX, speakerFrom: speakX + travel, otherX, otherFrom: otherX - otherTravel };
}

function easeInOut(k) {
  const c = Math.min(1, Math.max(0, k));
  return c * c * (3 - 2 * c);
}

function updateCharacters(s, local, p, t) {
  const chars = charGroup.children;
  if (!chars.length) return;
  const speaker = chars[0];
  const other = chars[1];
  const shot = s.shot;
  const marks = stageMarks(s);
  const limit = shot === 'close' ? 1.35 : shot === 'wide' ? 2.3 : 1.8;
  const clampX = (v) => Math.min(limit, Math.max(-limit, v));

  // 55% of the scene is the walk onto the mark, the rest is the beat there.
  const arrive = easeInOut(p / 0.55);
  const moving = 1 - arrive;
  const xOf = (from, to) => clampX(from + (to - from) * arrive);
  const speakerPosX = xOf(marks.speakerFrom, marks.speakX);

  speaker.position.set(speakerPosX, 0, 0.1);
  speaker.scale.setScalar(shot === 'close' ? 1.04 : 1.0);
  const speakerDir = Math.sign(marks.speakX - marks.speakerFrom) || -1;
  speaker.rotation.y = -0.08 + speakerDir * 0.95 * moving;
  speakerX = speakerPosX;

  if (other) {
    other.position.set(xOf(marks.otherFrom, marks.otherX), 0, 0.06);
    other.scale.setScalar(shot === 'close' ? 1.0 : 0.98);
    const otherDir = Math.sign(marks.otherX - marks.otherFrom) || 1;
    other.rotation.y = 0.55 + otherDir * 0.95 * moving;
  }

  for (const char of chars) {
    const parts = char.userData.parts;
    const seed = char === other ? 1.7 : 0;
    const bob = Math.sin(t * 3.2 + seed) * 0.018;
    char.position.y = bob;
    // Idle is never frozen: a slow weight shift keeps the toy alive.
    char.rotation.z = Math.sin(t * 1.1 + seed) * 0.012;
    setExpression(parts, s.expression);
    setPose(parts, s.pose, t);
    if (moving > 0.02 && s.pose !== 'run' && s.pose !== 'sleep') {
      // Walk cycle on the existing pivots; fades out as the character lands.
      const stride = Math.sin(t * 9.5 + seed) * moving;
      parts.armL.rotation.x += stride * 0.5;
      parts.armR.rotation.x -= stride * 0.5;
      parts.legL.rotation.x -= stride * 0.45;
      parts.legR.rotation.x += stride * 0.45;
      char.position.y += Math.abs(Math.sin(t * 9.5 + seed)) * 0.045 * moving;
    }
    const blink = ((t + seed) % 4.3) < 0.11 ? 0.12 : 1;
    for (const eye of parts.eyes) eye.scale.y *= blink;
    if (s.dialogue && s.pose !== 'sleep') {
      parts.mouth.scale.y *= 1 + 0.12 * Math.sin(t * 15 + seed);
    }
    parts.head.rotation.y = Math.sin(t * 1.2 + seed) * 0.035;
    parts.body.scale.y = 1 + Math.sin(t * 2.4 + seed) * 0.012;
    if (s.pose === 'run') char.position.y += Math.abs(Math.sin(t * 9.5)) * 0.05;
  }
}

function updateProp(local, p, t) {
  if (!currentProp) return;
  currentProp.position.y = currentProp.userData.baseY + Math.sin(t * 2.2) * 0.025;
  currentProp.rotation.y = Math.sin(t * 0.7) * 0.04;
}

function updateOverlay(s, local, p, t) {
  const caption = document.getElementById('caption');
  const sfx = document.getElementById('sfx');
  if (OVERLAY.drawCaptions) {
    caption.textContent = s.dialogue || s.narration || '';
    caption.style.display = caption.textContent ? 'block' : 'none';
  } else {
    caption.style.display = 'none';
  }
  const sfxText = SFX[s.sfx] || '';
  sfx.textContent = sfxText;
  sfx.style.display = sfxText && local < 1.35 ? 'block' : 'none';
  const hook = document.getElementById('hook');
  hook.style.display = OVERLAY.drawHook && OVERLAY.hook && t < 3.2 ? 'block' : 'none';
}

function renderAt(t) {
  const loc = locate(t);
  if (loc.index !== currentScene) buildScene(loc.index);
  const s = SCENES[loc.index];
  const p = Math.min(1, Math.max(0, loc.local / Math.max(loc.duration, 0.001)));
  updateCharacters(s, loc.local, p, t);
  updateProp(loc.local, p, t);
  updateCamera(s, loc.local, p, t);
  updateOverlay(s, loc.local, p, t);
  if (rainGroup) rainGroup.position.y = -((t * 7) % 2);
  renderer.render(scene, camera);
}

init();
buildScene(0);
renderAt(0);
window.renderAt = renderAt;
window.__ready = true;
