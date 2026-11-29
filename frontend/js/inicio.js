// ============================================================
// INICIO.JS / BIENVENIDA
// Saluda por el nombre y muestra el perfil.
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

})();
