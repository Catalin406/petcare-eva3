// ============================================================
// COMUN.JS / PIEZAS DE PANTALLA QUE USAN TODAS LAS PÁGINAS
// Cabecera con menú de 3 opciones, mensajes de éxito/error y utilidades.
// Nunca se arma HTML con texto de la base de datos (siempre textContent):
// así un nombre malicioso no puede ejecutar código en la página.
// ============================================================
"use strict";

// Crea un elemento: crear("div", { class: "tarjeta" }, "texto", otroElemento)
function crear(etiqueta, atributos = {}, ...hijos) {
    const nodo = document.createElement(etiqueta);
    Object.entries(atributos).forEach(([nombre, valor]) => {
        if (valor === false || valor === null || valor === undefined) return;
        if (nombre === "class") nodo.className = valor;
        else nodo.setAttribute(nombre, valor === true ? "" : valor);
    });
    hijos.flat().forEach((hijo) => {
        if (hijo === null || hijo === undefined || hijo === false) return;
        nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
    });
    return nodo;
}

// ------------------------------------------------------------
// PANTALLAS_POR_ROL: el ÚNICO lugar que dice qué pantallas ve cada rol.
// De aquí salen el menú, las tarjetas del inicio y la protección de cada página.
// El servidor sigue siendo quien manda: esto solo evita mostrar lo que no se puede usar.
// ------------------------------------------------------------
const PANTALLAS_POR_ROL = {
    ADMINISTRADOR: [
        { clave: "mascotas", texto: "Mascotas", enlace: "mascotas.html", icono: "🐶", ayuda: "Ver, buscar, agregar y corregir" },
        { clave: "citas", texto: "Citas", enlace: "citas.html", icono: "📅", ayuda: "Ver, pedir, cancelar y eliminar" },
        { clave: "horarios", texto: "Horarios", enlace: "horarios.html", icono: "🕒", ayuda: "Horas de atención de cada veterinario" },
    ],
    RECEPCIONISTA: [
        { clave: "mascotas", texto: "Mascotas", enlace: "mascotas.html", icono: "🐶", ayuda: "Ver, buscar, agregar y corregir" },
        { clave: "citas", texto: "Citas", enlace: "citas.html", icono: "📅", ayuda: "Ver, pedir y cancelar (con las horas libres)" },
    ],
    VETERINARIO: [
        { clave: "mascotas", texto: "Pacientes", enlace: "mascotas.html", icono: "🐶", ayuda: "Ver y buscar las mascotas" },
        { clave: "citas", texto: "Mi agenda", enlace: "citas.html", icono: "📅", ayuda: "Ver tus citas" },
    ],
    TUTOR: [
        { clave: "mascotas", texto: "Mis mascotas", enlace: "mascotas.html", icono: "🐶", ayuda: "Ver a tus mascotas" },
        { clave: "citas", texto: "Mis citas", enlace: "citas.html", icono: "📅", ayuda: "Ver y pedir una hora" },
    ],
};

function pantallasDelRol(rol) {
    return PANTALLAS_POR_ROL[rol] || [];
}

// Protege la página: sin sesión vuelve al ingreso; con sesión pero sin permiso para esta pantalla, vuelve a inicio.
// "clave" es la pantalla de la página ("mascotas", "citas", "horarios"); inicio no lleva clave.
function requerirSesion(clave) {
    if (!Sesion.token()) {
        window.location.href = "index.html";
        return false;
    }
    if (clave && !pantallasDelRol(Sesion.rol()).some((p) => p.clave === clave)) {
        window.location.href = "inicio.html";
        return false;
    }
    return true;
}

function cerrarSesion() {
    Sesion.cerrar();
    window.location.href = "index.html";
}

// Cabecera: nombre del sistema (lleva a inicio), menú con SOLO las pantallas del rol (máximo 3) y "Cerrar sesión".
function dibujarCabecera(paginaActual) {
    const contenedor = document.getElementById("cabecera");
    if (!contenedor) return;
    const datos = Sesion.datos() || { nombre: "", rol: "" };
    const menu = crear("nav", { "aria-label": "Menú principal", class: "menu" },
        pantallasDelRol(datos.rol).map((p) =>
            crear("a", { href: p.enlace, class: p.clave === paginaActual ? "activo" : "", "aria-current": p.clave === paginaActual ? "page" : false }, p.texto)));
    const boton = crear("button", { type: "button", class: "boton boton-claro" }, "Cerrar sesión");
    boton.addEventListener("click", cerrarSesion);

    contenedor.replaceChildren(
        crear("a", { href: "inicio.html", class: "marca" }, crear("span", { "aria-hidden": "true" }, "🐾"), " PetCare"),
        menu,
        crear("div", { class: "usuario" }, crear("span", {}, datos.nombre), boton),
    );
}

// ------------------------------------------------------------
// MENSAJES: éxito en verde, error en rojo. Siempre visibles hasta la próxima acción.
// ------------------------------------------------------------
function mostrarMensaje(tipo, texto) {
    const zona = document.getElementById("mensajes");
    if (!zona) return;
    const aviso = crear("div", { class: `mensaje mensaje-${tipo}`, role: tipo === "error" ? "alert" : "status" }, texto);
    zona.replaceChildren(aviso);
    aviso.scrollIntoView({ block: "nearest" });
}

function mostrarExito(texto = "Se guardó correctamente.") { mostrarMensaje("exito", texto); }

// Muestra un error de la API. Si el servidor dijo "401" (sesión terminada), vuelve al ingreso.
function mostrarError(error) {
    const texto = error instanceof ErrorApi ? error.mensaje || error.message : "Ocurrió un problema inesperado. Inténtalo otra vez.";
    mostrarMensaje("error", texto);
    if (error instanceof ErrorApi && error.estado === 401) {
        Sesion.cerrar();
        setTimeout(() => { window.location.href = "index.html"; }, 2500);
    }
}

// Pone los errores de cada campo debajo de su casilla (id "error-<campo>").
function mostrarErroresDeCampos(formulario, error) {
    formulario.querySelectorAll(".error-campo").forEach((n) => { n.textContent = ""; });
    if (!(error instanceof ErrorApi)) return;
    Object.entries(error.campos || {}).forEach(([campo, mensajes]) => {
        const sitio = formulario.querySelector(`[data-error="${campo}"]`);
        if (sitio) sitio.textContent = mensajes.join(" ");
    });
}

function limpiarErroresDeCampos(formulario) {
    formulario.querySelectorAll(".error-campo").forEach((n) => { n.textContent = ""; });
}

// Fecha y hora en Chile, en palabras simples: "28-11-2026 15:30"
function formatearFechaHora(iso) {
    const partes = new Intl.DateTimeFormat("es-CL", {
        timeZone: "America/Santiago", day: "2-digit", month: "2-digit", year: "numeric",
        hour: "2-digit", minute: "2-digit", hour12: false,
    }).formatToParts(new Date(iso));
    const valor = (tipo) => (partes.find((p) => p.type === tipo) || {}).value || "";
    return `${valor("day")}-${valor("month")}-${valor("year")} ${valor("hour")}:${valor("minute")}`;
}

// Mientras se espera a la API, el botón queda desactivado (evita enviar dos veces).
async function conBotonOcupado(boton, tarea) {
    const textoOriginal = boton.textContent;
    boton.disabled = true;
    boton.textContent = "Un momento…";
    try { return await tarea(); } finally { boton.disabled = false; boton.textContent = textoOriginal; }
}
