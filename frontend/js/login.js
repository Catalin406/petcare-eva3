// ============================================================
// LOGIN.JS / INICIAR SESIÓN
// Pide el token JWT a la API y lo guarda en sessionStorage.
// ============================================================
"use strict";

(function () {
    // Si ya hay sesión, no hace falta volver a entrar.
    if (Sesion.token()) {
        window.location.href = "inicio.html";
        return;
    }

    const formulario = document.getElementById("formulario-ingreso");
    const boton = document.getElementById("boton-ingresar");

    formulario.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        const username = formulario.elements.username.value.trim();
        const password = formulario.elements.password.value;
        if (!username || !password) {
            mostrarMensaje("error", "Escribe tu usuario y tu contraseña.");
            return;
        }
        try {
            const respuesta = await conBotonOcupado(boton, () =>
                llamar("/auth/token/", { metodo: "POST", json: { username, password }, esLogin: true }));
            Sesion.guardar(respuesta.access);
            window.location.href = "inicio.html";
        } catch (error) {
            mostrarError(error);
        }
    });
})();
