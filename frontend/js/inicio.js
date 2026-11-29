// ============================================================
// INICIO.JS / BIENVENIDA
// Saluda por el nombre y explica en 3 líneas qué puede hacer cada rol.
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

    // Tres líneas, según lo que cada rol puede hacer de verdad.
    const PASOS = {
        ADMINISTRADOR: [
            "Entra a «Mascotas» para buscar, agregar, corregir o eliminar una mascota.",
            "Entra a «Citas» para pedir una hora o cancelarla.",
            "Cuando veas «Se guardó correctamente», el cambio ya quedó guardado en la base de datos.",
        ],
        RECEPCIONISTA: [
            "Entra a «Mascotas» para buscar, agregar, corregir o eliminar una mascota.",
            "Entra a «Citas» para pedir una hora o cancelarla.",
            "Cuando veas «Se guardó correctamente», el cambio ya quedó guardado en la base de datos.",
        ],
        VETERINARIO: [
            "Entra a «Mascotas» para ver a tus pacientes y buscar por nombre.",
            "Entra a «Citas» para ver tu agenda.",
            "Para atender o escribir en una ficha clínica, usa el sistema completo de la clínica.",
        ],
        TUTOR: [
            "Entra a «Mascotas» para ver a tus mascotas.",
            "Entra a «Citas» para pedir una hora para tu mascota o cancelar una cita.",
            "Cuando veas «Se guardó correctamente», tu cambio ya quedó guardado.",
        ],
    };
    const lista = document.getElementById("pasos");
    (PASOS[datos.rol] || PASOS.TUTOR).forEach((paso) => lista.append(crear("li", {}, paso)));
})();
