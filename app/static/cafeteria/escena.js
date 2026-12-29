// El local en 3D. Lo usan la página de reservar y la de acomodar mesas.
//
// El modelo se hizo en Blender, donde la altura es Z; en la web es Y. Aquí todo se mide como en
// `app/floor.py` (x desde las ventanas, y desde la entrada) y `V` lo convierte.
import * as THREE from "../vendor/three/three.module.min.js";
import { GLTFLoader } from "../vendor/three/GLTFLoader.js";
import { OrbitControls } from "../vendor/three/OrbitControls.js";
import { RoomEnvironment } from "../vendor/three/RoomEnvironment.js";

const V = (x, y, z) => new THREE.Vector3(x, z, -y);
const mezcla = (a, b, t) => a + (b - a) * t;

/** Ancho y fondo que ocupa una mesa con su gente. Coincide con `modelo_de_mesa` en modelo.py. */
export function medidas({ seats, turned }) {
  const filas = Math.ceil(seats / 2);
  const [w, d] = seats === 1 ? [0.45, 0.45] : seats === 2 ? [0.75, 1.5] : [filas === 2 ? 1.25 : filas * 0.62, 1.5];
  return turned ? [d, w] : [w, d];
}

const COLORES = {
  chosen: { cubierta: "#f7a3b6", silla: "#8a1a40", patas: "#6b1230", base: "#6b1230" },
  off: { cubierta: "#c9bfc3", silla: "#9c8f94", patas: "#8b7f84", base: "#8b7f84", detalle: "#a89da1", hoja: "#8f9a92", loza: "#d8d0d3", cafe: "#8b7f84" },
  clash: { cubierta: "#e88a82", silla: "#b3261e", patas: "#8c1d17", base: "#8c1d17" },
};

// Hora, de dónde viene el sol, su color y fuerza, luz general, fondo y lámparas.
const HORAS = [
  [8, [-6, -7, 5], "#ffd2a0", 3.2, 0.55, "#f6dcd3", 0.25],
  [10, [-6, -4, 8], "#fff0dc", 3.8, 0.75, "#dff1e9", 0],
  [14, [-6, -1, 10], "#fff6ea", 3.9, 0.8, "#dff1e9", 0],
  [16.5, [-9, -1, 7.5], "#ffe0b4", 3.8, 0.65, "#f5e3d3", 0],
  [17.5, [-10, -3, 5.5], "#ffb478", 3.4, 0.5, "#f3c4ae", 0.45],
  [18.5, [-8, -6, 7], "#8f8fc8", 0.9, 0.26, "#8a5a72", 1],
  [19.5, [-6, -6, 9], "#8a96cf", 0.6, 0.18, "#4a2a42", 1.15],
];

/**
 * Dibuja el local dentro de `caja`. Con `alMover` las mesas se arrastran.
 * Devuelve `pintar(mesas, elegida, hora)`; cada mesa trae id, name, seats, x, y, turned y state.
 */
export async function abrirLocal(caja, { vistaInicial = "room", alElegir, alMover }) {
  const archivo = new GLTFLoader().loadAsync(caja.dataset.model);
  archivo.catch(() => {}); // El error se atiende en el `await`, más abajo.
  caja.hidden = false;
  const rotulos = caja.querySelector(".tags"), botones = caja.querySelector(".views");
  const pintor = new THREE.WebGLRenderer({ antialias: true });
  pintor.setPixelRatio(Math.min(devicePixelRatio, 2));
  pintor.toneMapping = THREE.NeutralToneMapping;
  pintor.shadowMap.enabled = true;
  pintor.shadowMap.type = THREE.PCFSoftShadowMap;
  pintor.shadowMap.autoUpdate = false; // Las sombras solo se recalculan si cambia algo.
  const lienzo = pintor.domElement;
  lienzo.setAttribute("aria-hidden", "true"); // La lista de mesas dice lo mismo en texto.
  const mundo = new THREE.Scene();
  mundo.background = new THREE.Color();
  mundo.environment = new THREE.PMREMGenerator(pintor).fromScene(new RoomEnvironment(), 0.04).texture;
  const camara = new THREE.PerspectiveCamera(28, 1, 0.05, 120);

  // --- Modelo y materiales ----------------------------------------------------------------
  const { scene: local } = await archivo;
  const papel = (m) => m.name.replace("Aforo ", "");
  const focos = new Set(), modelos = new Map();
  local.traverse((o) => {
    if (!o.isMesh) return;
    const p = papel(o.material);
    o.castShadow = p !== "vidrio" && p !== "foco";
    o.receiveShadow = true;
    if (p === "foco") focos.add(o.material);
    if (p === "piso") ajedrez(o);
  });
  for (const nodo of [...local.children]) {
    const cual = /^mesa(\d+)$/.exec(nodo.name);
    if (cual) { modelos.set(+cual[1], nodo); nodo.removeFromParent(); }
  }
  mundo.add(local);

  function ajedrez(o) { // Losetas de 50 cm; el patrón de Blender no viaja en el archivo.
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d");
    g.fillStyle = "#fbfbf7"; g.fillRect(0, 0, 128, 128);
    g.fillStyle = "#bfe3d3"; g.fillRect(0, 0, 64, 64); g.fillRect(64, 64, 64, 64);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8;
    const p = o.geometry.attributes.position, uv = new Float32Array(p.count * 2);
    for (let i = 0; i < p.count; i++) { uv[2 * i] = p.getX(i); uv[2 * i + 1] = -p.getZ(i); }
    o.geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    o.material.map = t; o.material.color.set("#fff");
  }

  const pintados = new Map();
  function material(original, aspecto) {
    const color = COLORES[aspecto]?.[papel(original)];
    if (!color) return original;
    const clave = `${aspecto} ${original.name}`;
    if (!pintados.has(clave)) {
      const m = original.clone();
      m.color.set(color); m.metalness = 0;
      pintados.set(clave, m);
    }
    return pintados.get(clave);
  }

  // --- Mesas ------------------------------------------------------------------------------
  const puestas = new Map(); // id -> { mesa, nodo, partes, blanco, rotulo }
  let elegida = null;
  function poner(mesa) {
    let p = puestas.get(mesa.id);
    if (p && p.mesa.seats !== mesa.seats) { quitar(mesa.id); p = null; }
    if (!p) {
      const nodo = modelos.get(mesa.seats).clone(), partes = [];
      nodo.traverse((o) => o.isMesh && partes.push([o, o.material]));
      const blanco = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1)); // Caja invisible: más fácil de tocar.
      blanco.visible = false; blanco.userData.id = mesa.id;
      const rotulo = document.createElement("label");
      rotulo.htmlFor = `mesa-${mesa.id}`;
      rotulos.append(rotulo); mundo.add(nodo, blanco);
      puestas.set(mesa.id, (p = { nodo, partes, blanco, rotulo }));
    }
    p.mesa = mesa;
    p.nodo.position.copy(V(mesa.x, mesa.y, 0));
    p.nodo.rotation.y = mesa.turned ? Math.PI / 2 : 0;
    const [w, d] = medidas(mesa);
    p.blanco.scale.set(w, 0.95, d); p.blanco.position.copy(V(mesa.x, mesa.y, 0.475)); p.blanco.updateMatrixWorld();
    const estado = mesa.state === "clash" ? "clash" : mesa.id === elegida ? "chosen" : mesa.state;
    const aspecto = estado === "small" || estado === "taken" ? "off" : estado;
    for (const [o, original] of p.partes) o.material = material(original, aspecto);
    p.rotulo.className = estado;
    p.rotulo.textContent = estado === "taken" ? "Ocupada" : mesa.name;
  }
  function quitar(id) {
    const p = puestas.get(id);
    p.nodo.removeFromParent(); p.blanco.removeFromParent(); p.blanco.geometry.dispose(); p.rotulo.remove();
    puestas.delete(id);
  }

  // --- Luz --------------------------------------------------------------------------------
  const sol = new THREE.DirectionalLight();
  sol.castShadow = true;
  sol.shadow.mapSize.set(2048, 2048);
  sol.shadow.radius = 3; sol.shadow.normalBias = 0.02; sol.shadow.bias = -0.0004;
  Object.assign(sol.shadow.camera, { left: -8, right: 8, top: 8, bottom: -8, near: 1, far: 45 });
  sol.target.position.copy(V(3.7, 2.2, 0));
  mundo.add(sol, sol.target);
  const lamparas = [[0.67, 6.26, 1.85, 5], [2, 6.26, 1.85, 5], [3.33, 6.26, 1.85, 5], [3.7, 3, 3.4, 16], [1.2, -2.6, 2.3, 7], [6, -2.6, 2.3, 7]].map(([x, y, z, fuerza]) => {
    const l = new THREE.PointLight("#ffb469", 0, 0, 1.7);
    l.position.copy(V(x, y, z)); l.userData.fuerza = fuerza; mundo.add(l);
    return l;
  });
  function ponerHora(h) {
    let i = 0;
    while (i < HORAS.length - 2 && h > HORAS[i + 1][0]) i++;
    const a = HORAS[i], b = HORAS[i + 1], t = Math.min(1, Math.max(0, (h - a[0]) / (b[0] - a[0])));
    const d = new THREE.Vector3(...a[1]).lerp(new THREE.Vector3(...b[1]), t).normalize().multiplyScalar(20);
    sol.position.copy(sol.target.position).add(V(d.x, d.y, d.z));
    sol.color.set(a[2]).lerp(new THREE.Color(b[2]), t);
    sol.intensity = mezcla(a[3], b[3], t);
    mundo.environmentIntensity = mezcla(a[4], b[4], t);
    mundo.background.set(a[5]).lerp(new THREE.Color(b[5]), t);
    const l = mezcla(a[6], b[6], t);
    for (const f of lamparas) f.intensity = f.userData.fuerza * l;
    for (const f of focos) f.emissiveIntensity = 0.4 + 5 * l;
  }

  // --- Tocar y arrastrar ------------------------------------------------------------------
  const rayo = new THREE.Raycaster(), punto = new THREE.Vector2(), suelo = new THREE.Plane(V(0, 0, 1), 0), donde = new THREE.Vector3();
  let vista = vistaInicial, abajo = null, arrastre = null;
  function apuntar(ev) {
    const r = lienzo.getBoundingClientRect();
    punto.set(((ev.clientX - r.left) / r.width) * 2 - 1, 1 - ((ev.clientY - r.top) / r.height) * 2);
    rayo.setFromCamera(punto, camara);
  }
  function bajo(ev) {
    if (vista === "seat") return null;
    apuntar(ev);
    const p = puestas.get(rayo.intersectObjects([...puestas.values()].map((x) => x.blanco))[0]?.object.userData.id);
    return p && (alMover || p.mesa.state === "free") ? p.mesa : null;
  }
  // Se registra antes que OrbitControls para apagarlo a tiempo cuando se arrastra una mesa.
  lienzo.addEventListener("pointerdown", (ev) => {
    if (!ev.isPrimary) return;
    abajo = [ev.clientX, ev.clientY];
    const mesa = alMover && bajo(ev);
    if (!mesa) return;
    rayo.ray.intersectPlane(suelo, donde);
    arrastre = { id: mesa.id, dx: mesa.x - donde.x, dy: mesa.y + donde.z };
    mando.enabled = false;
    lienzo.setPointerCapture(ev.pointerId);
    alElegir(mesa.id);
  });
  lienzo.addEventListener("pointermove", (ev) => {
    if (arrastre && ev.isPrimary) {
      apuntar(ev);
      if (rayo.ray.intersectPlane(suelo, donde)) alMover(arrastre.id, donde.x + arrastre.dx, -donde.z + arrastre.dy);
    } else if (!ev.buttons && ev.pointerType === "mouse") {
      const mesa = bajo(ev);
      lienzo.classList.toggle("on-table", !!mesa);
      for (const [id, p] of puestas) p.rotulo.classList.toggle("hover", id === mesa?.id);
    }
  });
  const soltar = (ev) => {
    if (!ev.isPrimary) return;
    const quieto = abajo && Math.hypot(ev.clientX - abajo[0], ev.clientY - abajo[1]) < 7;
    if (ev.type === "pointerup" && quieto && !arrastre) { const mesa = bajo(ev); if (mesa) alElegir(mesa.id); }
    abajo = arrastre = null;
    mando.enabled = true;
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);

  // --- Cámara -----------------------------------------------------------------------------
  const mando = new OrbitControls(camara, lienzo);
  // En el celular, deslizar hacia abajo sigue moviendo la página, salvo donde se arrastran mesas.
  lienzo.style.touchAction = alMover ? "none" : "pan-y";
  mando.enableZoom = matchMedia("(pointer: coarse)").matches; // La rueda del ratón es para la página.
  mando.enablePan = false;
  const esquinas = [[-0.2, -3.7, 0], [7.6, -3.7, 0], [-0.2, 8.1, 3], [7.6, 8.1, 3], [-0.2, 0, 3], [7.6, 8.1, 0], [-0.2, -3.7, 1.6], [7.6, -3.7, 1.6]].map((p) => V(...p));
  function encuadre(direccion, mira, [lados, arriba, base]) { // La distancia más corta donde cabe todo.
    const c = camara.clone();
    c.fov = 28; c.updateProjectionMatrix();
    let cerca = 5, lejos = 90;
    for (let k = 0; k < 24; k++) {
      const d = (cerca + lejos) / 2;
      c.position.copy(mira).addScaledVector(direccion, d); c.lookAt(mira); c.updateMatrixWorld();
      const cabe = esquinas.every((e) => { const p = e.clone().project(c); return Math.abs(p.x) < lados && p.y < arriba && p.y > -base; });
      if (cabe) lejos = d; else cerca = d;
    }
    return mira.clone().addScaledVector(direccion, lejos);
  }
  function destino(v) {
    const angosto = caja.clientWidth < 560;
    if (v === "seat") {
      const { mesa } = puestas.get(elegida), barra = V(2.6, 7, 0.95), lugar = V(mesa.x, mesa.y, 0);
      let ojo = lugar.clone().add(V(0.12, 0, 1.42));
      if (mesa.seats > 1) { // De los dos lados de la mesa, el que la deja entre la persona y la barra.
        const lados = [-0.62, 0.62].map((s) => lugar.clone().add(mesa.turned ? V(s, 0.02, 1.28) : V(0.02, s, 1.28)));
        ojo = lados[0].distanceTo(barra) > lados[1].distanceTo(barra) ? lados[0] : lados[1];
      }
      return { lugar: ojo, mira: ojo.clone().add(barra.sub(ojo).normalize().multiplyScalar(0.02)), fov: angosto ? 72 : 58 };
    }
    const mira = V(3.7, v === "top" ? 2.2 : 2.1, v === "top" ? 0 : 0.5);
    const [direccion, margen] = v === "top" // En pantallas anchas el local se acuesta para llenar el espacio.
      ? [angosto ? [0, -0.02, 1] : [0.02, 0, 1], [0.95, 0.94, 0.78]]
      : angosto ? [[0.62, -1, 1.15], [1, 0.98, 0.8]] : [[1, -0.62, 0.8], [0.97, 0.96, 0.84]];
    return { lugar: encuadre(V(...direccion).normalize(), mira, margen), mira, fov: 28 };
  }
  let viaje = 0;
  function ir(v, rapido) {
    vista = v;
    for (const b of botones.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", b.dataset.view === v);
    rotulos.hidden = v === "seat";
    const a = { lugar: camara.position.clone(), giro: camara.quaternion.clone(), fov: camara.fov }, b = destino(v);
    const guia = camara.clone();
    guia.position.copy(b.lugar); guia.lookAt(b.mira);
    const dura = rapido || matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1100;
    const turno = ++viaje, inicio = performance.now();
    mando.enabled = false;
    const paso = (ahora) => {
      if (turno !== viaje) return;
      const u = dura ? Math.min(1, Math.max(0, (ahora - inicio) / dura)) : 1, t = u * u * (3 - 2 * u);
      camara.position.lerpVectors(a.lugar, b.lugar, t);
      camara.quaternion.slerpQuaternions(a.giro, guia.quaternion, t);
      camara.fov = mezcla(a.fov, b.fov, t); camara.updateProjectionMatrix();
      if (u < 1) { dibujar(); requestAnimationFrame(paso); return; }
      Object.assign(mando, v === "seat" // Sentado se mira alrededor; de pie se gira el local.
        ? { minPolarAngle: 1.1, maxPolarAngle: 2, minDistance: 0.02, maxDistance: 0.02, rotateSpeed: -0.35 }
        : { minPolarAngle: 0, maxPolarAngle: 1.35, minDistance: 8, maxDistance: 60, rotateSpeed: 0.7 });
      mando.target.copy(b.mira); mando.enabled = true; mando.update();
      pedir();
    };
    if (dura) requestAnimationFrame(paso); else paso(inicio);
  }
  botones.addEventListener("click", (ev) => ev.target.dataset.view && ir(ev.target.dataset.view));

  // --- Dibujar solo cuando algo cambia ----------------------------------------------------
  let pendiente = false;
  function pedir() {
    if (pendiente) return;
    pendiente = true;
    requestAnimationFrame(() => { pendiente = false; dibujar(); });
  }
  const p = new THREE.Vector3();
  function dibujar() {
    pintor.render(mundo, camara);
    const w = caja.clientWidth, h = caja.clientHeight;
    for (const { rotulo, mesa } of puestas.values()) {
      p.copy(V(mesa.x, mesa.y, 1.12)).project(camara);
      rotulo.style.transform = `translate(${((p.x + 1) * w) / 2}px, ${((1 - p.y) * h) / 2}px) translate(-50%, -100%)`;
    }
  }
  mando.addEventListener("change", pedir);

  function pintar(mesas, nueva, hora) {
    const antes = elegida;
    elegida = nueva;
    const ids = new Set(mesas.map((m) => m.id));
    for (const id of [...puestas.keys()]) if (!ids.has(id)) quitar(id);
    mesas.forEach(poner);
    ponerHora(hora);
    pintor.shadowMap.needsUpdate = true;
    const silla = botones.querySelector("[data-view=seat]");
    if (silla) silla.disabled = !puestas.has(elegida);
    if (vista === "seat" && elegida !== antes) ir(puestas.has(elegida) ? "seat" : "room"); else pedir();
  }

  caja.prepend(lienzo);
  caja.querySelector(".scene-wait").remove();
  botones.hidden = false;
  const ajustar = () => {
    if (!caja.clientWidth) return;
    pintor.setSize(caja.clientWidth, caja.clientHeight, false);
    camara.aspect = caja.clientWidth / caja.clientHeight;
    ir(vista, true);
  };
  new ResizeObserver(ajustar).observe(caja);
  return { pintar };
}
