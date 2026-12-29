// Arrastrar mesas en el plano. Los campos del formulario son los que mandan: aquí solo se llenan.
import { abrirLocal, medidas } from "./escena.js";

const caja = document.getElementById("local"), forma = document.getElementById("acomodo"), aviso = document.getElementById("encimadas"), girar = document.getElementById("girar");
const ANCHO = Number(forma.dataset.width), FRENTE = Number(forma.dataset.front), FONDO = Number(forma.dataset.back);
const MOSTRADOR = { name: "la barra", caja: [0, 4, 5.9, FONDO] };
const filas = [...forma.querySelectorAll("fieldset")].map((f) => ({
  f, id: Number(f.dataset.table), name: f.dataset.name, seats: Number(f.dataset.seats),
  x: f.querySelector("[name^=x-]"), y: f.querySelector("[name^=y-]"), giro: f.querySelector("[type=checkbox]"), boton: f.querySelector("button"),
}));
const numero = (campo) => (campo.value.trim() ? Number(campo.value.replace(",", ".")) : NaN);
const entre = (v, a, b) => Math.min(b, Math.max(a, v));
let local = null, elegida = null;

const leer = () => filas.map(({ id, name, seats, x, y, giro }) => ({ id, name, seats, x: numero(x), y: numero(y), turned: giro.checked, state: "free" }))
  .filter((m) => m.x >= 0 && m.x <= ANCHO && m.y >= FRENTE && m.y <= FONDO);

function choques(mesas) { // Pares que se enciman, contando el espacio de las sillas.
  const cajas = mesas.map((m) => { const [w, d] = medidas(m); return { m, name: m.name, caja: [m.x - w / 2, m.x + w / 2, m.y - d / 2, m.y + d / 2] }; });
  const pares = [], todas = [...cajas, MOSTRADOR];
  cajas.forEach((a, i) => todas.slice(i + 1).forEach((b) => {
    if (a.caja[0] < b.caja[1] && b.caja[0] < a.caja[1] && a.caja[2] < b.caja[3] && b.caja[2] < a.caja[3]) {
      a.m.state = "clash"; if (b.m) b.m.state = "clash";
      pares.push(`${a.name} con ${b.name}`);
    }
  }));
  return pares;
}

function actualizar() {
  const mesas = leer(), pares = choques(mesas), puestas = new Set(mesas.map((m) => m.id));
  aviso.hidden = !pares.length;
  aviso.textContent = `Se enciman: ${pares.join(", ")}.`;
  for (const fila of filas) {
    fila.f.classList.toggle("chosen", fila.id === elegida);
    fila.boton.hidden = false;
    fila.boton.textContent = puestas.has(fila.id) ? "Quitar del plano" : "Poner en el plano";
  }
  girar.disabled = !puestas.has(elegida);
  local?.pintar(mesas, elegida, 12);
}

function mover(id, x, y) {
  const fila = filas.find((f) => f.id === id), [w, d] = medidas({ seats: fila.seats, turned: fila.giro.checked });
  fila.x.value = entre(x, w / 2, ANCHO - w / 2).toFixed(2);
  fila.y.value = entre(y, FRENTE + d / 2, FONDO - d / 2).toFixed(2);
  actualizar();
}

for (const fila of filas) {
  fila.f.addEventListener("focusin", () => { elegida = fila.id; actualizar(); });
  fila.f.addEventListener("input", actualizar);
  fila.boton.addEventListener("click", () => {
    elegida = fila.id;
    if (fila.x.value || fila.y.value) { fila.x.value = fila.y.value = ""; actualizar(); }
    else mover(fila.id, 3.9, 3.6);
  });
}

girar.addEventListener("click", () => {
  const fila = filas.find((f) => f.id === elegida);
  fila.giro.checked = !fila.giro.checked;
  mover(fila.id, numero(fila.x), numero(fila.y)); // Ya girada podría salirse por un muro.
});

actualizar();
try {
  caja.classList.add("arranging");
  local = await abrirLocal(caja, { vistaInicial: "top", alElegir: (id) => { elegida = id; actualizar(); }, alMover: mover });
  actualizar();
} catch (error) {
  console.error(error);
  caja.hidden = true;
}
