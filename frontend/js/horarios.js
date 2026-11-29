// ============================================================
// HORARIOS.JS / HORAS DE ATENCIÓN DE CADA VETERINARIO (SOLO ADMINISTRADOR)
// Lista las franjas semanales de un veterinario, y permite agregar o quitar una.
// La recepción NO entra aquí: ve las horas libres dentro de «Citas». El servidor
// también rechaza (403) cualquier cambio que no venga de un administrador.
// ============================================================
"use strict";

(function () {
    if (!requerirSesion("horarios")) return;
    dibujarCabecera("horarios");

    if (!Permisos.editarHorarios(Sesion.rol())) return;   // refuerzo: solo el administrador edita

    const DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];

    const lista = document.getElementById("lista");
    const vacio = document.getElementById("vacio");
    const selectProfesional = document.getElementById("profesional");
    const formulario = document.getElementById("formulario");
    const selectDia = document.getElementById("dia");

    selectDia.replaceChildren(...DIAS.map((d, i) => crear("option", { value: i }, d)));

    function tarjeta(franja) {
        const quitar = crear("button", { type: "button", class: "boton boton-peligro" }, "Quitar");
        quitar.addEventListener("click", () => quitarFranja(franja, quitar).catch(mostrarError));
        return crear("article", { class: "tarjeta" },
            crear("h2", {}, DIAS[franja.dia_semana]),
            crear("div", {}, `${franja.hora_inicio.slice(0, 5)} a ${franja.hora_fin.slice(0, 5)}`),
            crear("div", { class: "subtitulo" }, `Una hora cada ${franja.duracion_bloque_min} minutos`),
            crear("div", { class: "acciones" }, quitar));
    }

    async function cargar() {
        lista.replaceChildren();
        const id = selectProfesional.value;
        if (!id) { vacio.hidden = false; return; }
        try {
            const franjas = await traerTodos(`/disponibilidades/?profesional=${id}&ordering=dia_semana`);
            franjas.forEach((f) => lista.append(tarjeta(f)));
            vacio.hidden = franjas.length > 0;
        } catch (error) {
            mostrarError(error);
        }
    }

    async function quitarFranja(franja, boton) {
        if (!window.confirm(`¿Quitar la franja del ${DIAS[franja.dia_semana].toLowerCase()} de ${franja.hora_inicio.slice(0, 5)} a ${franja.hora_fin.slice(0, 5)}?`)) return;
        try {
            await conBotonOcupado(boton, () => llamar(`/disponibilidades/${franja.id}/`, { metodo: "DELETE" }));
            mostrarExito("Se guardó correctamente. La franja fue quitada.");
            await cargar();
        } catch (error) {
            mostrarError(error);
        }
    }

    formulario.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        limpiarErroresDeCampos(formulario);
        const cuerpo = {
            profesional: Number(selectProfesional.value),
            dia_semana: Number(formulario.elements.dia.value),
            hora_inicio: formulario.elements.desde.value,
            hora_fin: formulario.elements.hasta.value,
            duracion_bloque_min: Number(formulario.elements.bloque.value),
        };
        try {
            await conBotonOcupado(document.getElementById("boton-guardar"), () => llamar("/disponibilidades/", { metodo: "POST", json: cuerpo }));
            mostrarExito("Se guardó correctamente. La franja quedó agregada.");
            await cargar();
        } catch (error) {
            mostrarError(error);       // el servidor explica el problema (por ejemplo, si se cruza con otra franja)
        }
    });

    selectProfesional.addEventListener("change", () => cargar().catch(mostrarError));

    async function iniciar() {
        try {
            const profesionales = await traerTodos("/profesionales/?activo=true");
            selectProfesional.replaceChildren(...profesionales.map((p) => crear("option", { value: p.id }, `${p.nombre} · ${p.especialidad}`)));
        } catch (error) {
            mostrarError(error);
            return;
        }
        await cargar();
    }
    iniciar().catch(mostrarError);
})();
