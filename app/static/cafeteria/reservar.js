// Une la vista 3D con el formulario de reservar, que funciona igual sin ella.
import { abrirLocal } from "./escena.js";

const $ = (id) => document.getElementById(id);
const busqueda = $("busqueda");
const marcada = () => Number(document.querySelector("input[name=mesa]:checked")?.value) || null;
let local = null;

function actualizar() {
  const radio = document.querySelector("input[name=mesa]:checked");
  if (radio && $("mesa-nombre")) {
    $("mesa-nombre").textContent = radio.dataset.name;
    $("mesa-detalle").textContent = radio.dataset.detail;
  }
  const caja = $("local");
  if (local) local.pintar(JSON.parse(caja.dataset.tables), marcada(), Number(caja.dataset.hour));
}

function elegir(id) {
  const radio = $(`mesa-${id}`);
  if (radio && !radio.disabled) { radio.checked = true; actualizar(); }
}

// Al cambiar día, hora o personas se pide la misma página y se cambia solo lo necesario, para no
// volver a cargar el local ni borrar lo que la persona ya escribió.
let turno = 0;
async function buscar() {
  const url = `${location.pathname}?${new URLSearchParams(new FormData(busqueda))}`;
  const mio = ++turno, resultado = $("resultado");
  resultado.classList.add("busy");
  try {
    const respuesta = await fetch(url);
    const pagina = new DOMParser().parseFromString(await respuesta.text(), "text/html");
    if (mio !== turno) return; // Ya se pidió otra búsqueda después de esta.
    const nuevo = pagina.getElementById("resultado");
    // Sin resultado hay un error que explicar, o la sesión se cerró: que lo muestre la página.
    if (!respuesta.ok || !nuevo || !nuevo.querySelector("#local") !== !$("local")) return location.assign(url);
    const id = marcada(), escrito = ["guest_name", "note"].map((n) => [n, $(n)?.value]);
    resultado.querySelector(".summary").replaceWith(nuevo.querySelector(".summary"));
    resultado.querySelector("form").action = nuevo.querySelector("form").getAttribute("action");
    if ($("local")) Object.assign($("local").dataset, { ...nuevo.querySelector("#local").dataset });
    for (const parte of ["mesas", "ficha"]) $(parte).replaceWith(nuevo.querySelector(`#${parte}`));
    for (const [n, valor] of escrito) if (valor !== undefined && $(n)) $(n).value = valor;
    const radio = id && $(`mesa-${id}`);
    if (radio && !radio.disabled) radio.checked = true;
    history.replaceState(null, "", url);
    actualizar();
  } catch {
    location.assign(url);
  } finally {
    if (mio === turno) resultado.classList.remove("busy");
  }
}
busqueda.addEventListener("submit", (ev) => { ev.preventDefault(); buscar(); });
busqueda.addEventListener("change", (ev) => ev.target.value && buscar());
$("resultado").addEventListener("change", (ev) => ev.target.name === "mesa" && actualizar());

actualizar();
const caja = $("local");
if (caja) {
  try {
    local = await abrirLocal(caja, { alElegir: elegir });
    actualizar();
  } catch (error) {
    console.error(error);
    caja.hidden = true; // Sin 3D queda la lista de mesas, que tiene todo.
  }
}
