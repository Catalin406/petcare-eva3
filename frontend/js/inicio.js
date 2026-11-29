// ============================================================
// INICIO.JS / BIENVENIDA
// Saluda por el nombre y muestra el perfil y las pantallas del rol.
// ============================================================
"use strict";

(function () {
    if (!requerirSesion()) return;
    dibujarCabecera("inicio");

    const datos = Sesion.datos() || { nombre: "", rol: "" };
    const NOMBRES_DE_ROL = {
        ADMINISTRADOR: "Administrador/a", RECEPCIONISTA: "Recepcionista",
        VETERINARIO: "Veterinario/a", TUTOR: "Tutor/a de mascotas",
    };
    document.getElementById("saludo").textContent = `Hola, ${datos.nombre || "bienvenido/a"}`;
    document.getElementById("rol").textContent = `Tu perfil: ${NOMBRES_DE_ROL[datos.rol] || datos.rol}`;

    // Solo las pantallas que este rol puede usar
    document.getElementById("tarjetas").replaceChildren(...pantallasDelRol(datos.rol).map((p) =>
        crear("a", { class: "tarjeta-grande", href: p.enlace },
            crear("span", { class: "icono", "aria-hidden": "true" }, p.icono),
            crear("strong", {}, p.texto),
            crear("span", {}, p.ayuda))));

})();
