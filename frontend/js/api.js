// ============================================================
// API.JS / TODO LO QUE HABLA CON LA API (sin tocar la pantalla)
// Una sola función, llamar(), hace todas las consultas: agrega el token,
// entiende las respuestas y traduce los errores a mensajes claros en español.
// Necesita config.js (API_BASE) cargado antes.
// ============================================================
"use strict";

const CLAVE_TOKEN = "petcare_token";

// ------------------------------------------------------------
// SESIÓN: el token (JWT) vive en sessionStorage, así se borra al cerrar la pestaña.
// ------------------------------------------------------------
const Sesion = {
    guardar(token) { sessionStorage.setItem(CLAVE_TOKEN, token); },
    token() { return sessionStorage.getItem(CLAVE_TOKEN); },
    cerrar() { sessionStorage.removeItem(CLAVE_TOKEN); },

    // Nombre y rol vienen DENTRO del token. Sirven para decidir qué botones mostrar;
    // la seguridad real la hace el servidor, que revisa el permiso en cada consulta.
    datos() {
        const token = this.token();
        if (!token) return null;
        try {
            const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
            const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
            const carga = JSON.parse(new TextDecoder().decode(bytes));
            return { nombre: carga.nombre || "", rol: carga.rol || "" };
        } catch (error) {
            return null;
        }
    },
    rol() { const d = this.datos(); return d ? d.rol : ""; },
};

// ------------------------------------------------------------
// PERMISOS EN PANTALLA (reflejan lo que la API permite a cada rol)
// ------------------------------------------------------------
const Permisos = {
    escribirMascotas: (rol) => ["ADMINISTRADOR", "RECEPCIONISTA"].includes(rol),
    pedirCitas: (rol) => ["ADMINISTRADOR", "RECEPCIONISTA", "TUTOR"].includes(rol),
    cancelarCitas: (rol) => ["ADMINISTRADOR", "RECEPCIONISTA", "TUTOR"].includes(rol),
    eliminarCitas: (rol) => rol === "ADMINISTRADOR",       // solo el administrador borra una cita
    editarHorarios: (rol) => rol === "ADMINISTRADOR",      // solo el administrador cambia las horas de atención
};

// ------------------------------------------------------------
// ERRORES: se traducen a frases simples en español
// ------------------------------------------------------------
const ETIQUETAS = {
    username: "Usuario", password: "Contraseña", nombre: "Nombre", especie: "Especie", sexo: "Sexo",
    fecha_nacimiento: "Fecha de nacimiento", tutor: "Dueño/a", foto: "Foto", mascota: "Mascota",
    profesional: "Veterinario", inicio: "Fecha y hora", motivo: "Motivo", raza: "Raza",
};

class ErrorApi extends Error {
    constructor(estado, mensaje, campos = {}) {
        super(mensaje);
        this.estado = estado;   // número HTTP (0 = no hubo conexión)
        this.campos = campos;   // errores por campo: { nombre: ["Este campo es requerido."] }
    }
}

// Convierte lo que responde la API (objeto, lista o texto) en { campos, generales }.
function ordenarErrores(datos) {
    const campos = {};
    const generales = [];
    if (Array.isArray(datos)) {
        datos.forEach((m) => generales.push(String(m)));
    } else if (datos && typeof datos === "object") {
        Object.entries(datos).forEach(([campo, valor]) => {
            const mensajes = (Array.isArray(valor) ? valor : [valor]).map((m) =>
                typeof m === "object" ? Object.values(m).flat().join(" ") : String(m));
            if (["detail", "non_field_errors", "__all__", "message"].includes(campo)) generales.push(...mensajes);
            else campos[campo] = mensajes;
        });
    }
    return { campos, generales };
}

function crearError(estado, datos, esLogin) {
    if (estado === 401) {
        return new ErrorApi(401, esLogin
            ? "Usuario o contraseña incorrectos."
            : "Tu sesión terminó, inicia sesión otra vez.");
    }
    if (estado === 403) return new ErrorApi(403, "No tienes permiso para hacer esto.");
    if (estado === 429) return new ErrorApi(429, "Estás haciendo demasiadas solicitudes, espera unos segundos.");
    if (estado === 404) return new ErrorApi(404, "No se encontró lo que buscas. Puede que ya no exista.");
    if (estado >= 500) return new ErrorApi(estado, "El servidor tuvo un problema. Inténtalo de nuevo en unos minutos.");
    // 400 y otros: errores de validación, campo por campo
    const { campos, generales } = ordenarErrores(datos);
    const lineas = [...generales];
    Object.entries(campos).forEach(([campo, mensajes]) => {
        lineas.push(`${ETIQUETAS[campo] || campo}: ${mensajes.join(" ")}`);
    });
    return new ErrorApi(estado, lineas.length ? lineas.join(" ") : "No se pudo completar la acción. Revisa los datos.", campos);
}

// ------------------------------------------------------------
// LA FUNCIÓN PRINCIPAL
//   llamar("/mascotas/")                                  -> GET
//   llamar("/citas/", { metodo: "POST", json: {...} })    -> envía JSON
//   llamar("/mascotas/", { metodo: "POST", formulario })  -> envía un FormData (con foto)
// Devuelve los datos ya convertidos, o null si no hay contenido (204).
// ------------------------------------------------------------
async function llamar(ruta, { metodo = "GET", json = null, formulario = null, esLogin = false } = {}) {
    const cabeceras = { Accept: "application/json" };
    const token = Sesion.token();
    if (!esLogin && token) cabeceras.Authorization = `Bearer ${token}`;

    let cuerpo;
    if (formulario) {
        cuerpo = formulario;                      // el navegador agrega el Content-Type solo
    } else if (json !== null) {
        cabeceras["Content-Type"] = "application/json";
        cuerpo = JSON.stringify(json);
    }

    let respuesta;
    try {
        respuesta = await fetch(API_BASE + ruta, { method: metodo, headers: cabeceras, body: cuerpo });
    } catch (error) {
        throw new ErrorApi(0, "No se pudo conectar con el servidor. Revisa tu internet e inténtalo de nuevo.");
    }

    let datos = null;
    if (respuesta.status !== 204) {
        try { datos = await respuesta.json(); } catch (error) { datos = null; }
    }
    if (!respuesta.ok) throw crearError(respuesta.status, datos, esLogin);
    if (respuesta.status === 204) return null;
    return datos;
}

// Trae TODAS las páginas de una lista (la API entrega de a 10).
// Se pide ?page=N en vez de seguir "next": así siempre se usa la dirección de la API Gateway.
async function traerTodos(ruta) {
    const todos = [];
    const union = ruta.includes("?") ? "&" : "?";
    for (let pagina = 1; pagina <= 50; pagina++) {
        const datos = await llamar(`${ruta}${union}page=${pagina}`);
        todos.push(...datos.results);
        if (!datos.next) break;
    }
    return todos;
}

// ------------------------------------------------------------
// FOTOS: la foto puede venir de dos formas
//   - dirección prefirmada de S3 (otro sitio, dura 5 min): sirve directo en <img>.
//   - dirección de la propia API (modo disco): pide el token, así que se descarga con fetch.
// ------------------------------------------------------------
async function cargarFoto(img, url) {
    if (!url) return;
    if (!url.startsWith(API_BASE)) { img.src = url; return; }
    try {
        const respuesta = await fetch(url, { headers: { Authorization: `Bearer ${Sesion.token()}` } });
        if (respuesta.ok) img.src = URL.createObjectURL(await respuesta.blob());
    } catch (error) { /* sin foto: se queda la huellita */ }
}
