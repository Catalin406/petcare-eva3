// ============================================================
// CITAS.JS / LISTA DE CITAS, PEDIR CITA Y CANCELAR CITA
// Las reglas (horario libre, sin solapes, anticipación mínima del tutor) las aplica
// el servidor: si algo no se puede, aquí se muestra su mensaje en español.
// ============================================================
"use strict";

(function () {
    if (!requerirSesion("citas")) return;
    dibujarCabecera("citas");

    const rol = Sesion.rol();
    const puedePedir = Permisos.pedirCitas(rol);
    const puedeCancelar = Permisos.cancelarCitas(rol);
    const puedeEliminar = Permisos.eliminarCitas(rol);        // solo el administrador

    const lista = document.getElementById("lista");
    const vacio = document.getElementById("vacio");
    const botonMas = document.getElementById("boton-mas");
    const botonPedir = document.getElementById("boton-pedir");
    const dialogo = document.getElementById("dialogo");
    const formulario = document.getElementById("formulario");
    const selectHora = document.getElementById("hora");

    let pagina = 1;
    let horarios = [];     // bloques libres del veterinario y fecha elegidos

    if (rol === "TUTOR") document.querySelector("h1").textContent = "Mis citas";
    if (rol === "VETERINARIO") document.querySelector("h1").textContent = "Mi agenda";
    document.getElementById("subtitulo").textContent = rol === "TUTOR" ? "Aquí ves las citas de tus mascotas."
        : rol === "VETERINARIO" ? "Esta es tu agenda." : "Revisa, pide o cancela citas.";
    botonPedir.hidden = !puedePedir;

    // ------------------------------------------------------------
    // LISTA
    // ------------------------------------------------------------
    function tarjeta(c) {
        const activa = ["PROGRAMADA", "CONFIRMADA"].includes(c.estado);
        const elemento = crear("article", { class: "tarjeta" },
            crear("h2", {}, formatearFechaHora(c.inicio)),
            crear("div", {}, `${c.mascota_nombre} con ${c.profesional_nombre}`),
            crear("div", { class: "subtitulo" }, c.motivo),
            crear("p", { class: "separado-arriba" }, crear("span", { class: `etiqueta etiqueta-${c.estado.toLowerCase()}` }, c.estado_display)),
        );
        const acciones = crear("div", { class: "acciones" });
        if (activa && puedeCancelar) {
            const cancelar = crear("button", { type: "button", class: "boton boton-peligro" }, "Cancelar cita");
            cancelar.addEventListener("click", () => cancelarCita(c, cancelar).catch(mostrarError));
            acciones.append(cancelar);
        }
        if (puedeEliminar) {
            const eliminar = crear("button", { type: "button", class: "boton boton-claro" }, "Eliminar cita");
            eliminar.addEventListener("click", () => eliminarCita(c, eliminar).catch(mostrarError));
            acciones.append(eliminar);
        }
        if (acciones.children.length) elemento.append(acciones);
        return elemento;
    }

    async function cargar({ reiniciar }) {
        if (reiniciar) { pagina = 1; lista.replaceChildren(); }
        const parametros = new URLSearchParams({ page: pagina, ordering: "-inicio" });
        const estado = document.getElementById("filtro-estado").value;
        if (estado) parametros.set("estado", estado);
        try {
            const datos = await llamar(`/citas/?${parametros}`);
            datos.results.forEach((c) => lista.append(tarjeta(c)));
            botonMas.hidden = !datos.next;
            const sinNada = lista.children.length === 0;
            vacio.hidden = !sinNada;
            if (sinNada) {
                vacio.textContent = estado ? "No hay citas con ese estado."
                    : puedePedir ? "Aún no hay citas. Pulsa «Pedir cita»." : "Aún no hay citas para mostrar.";
            }
        } catch (error) {
            mostrarError(error);
        }
    }

    document.getElementById("filtro-estado").addEventListener("change", () => cargar({ reiniciar: true }).catch(mostrarError));
    botonMas.addEventListener("click", () => { pagina += 1; cargar({ reiniciar: false }).catch(mostrarError); });

    // ------------------------------------------------------------
    // CANCELAR
    // ------------------------------------------------------------
    async function cancelarCita(c, boton) {
        if (!window.confirm(`¿Cancelar la cita de ${c.mascota_nombre} del ${formatearFechaHora(c.inicio)}?`)) return;
        try {
            await conBotonOcupado(boton, () => llamar(`/citas/${c.id}/cancelar/`, { metodo: "POST" }));
            mostrarExito("Se guardó correctamente. La cita quedó cancelada.");
            await cargar({ reiniciar: true });
        } catch (error) {
            mostrarError(error);
        }
    }

    // ------------------------------------------------------------
    // ELIMINAR (solo administrador; el servidor lo vuelve a comprobar)
    // ------------------------------------------------------------
    async function eliminarCita(c, boton) {
        if (!window.confirm(`¿Eliminar la cita de ${c.mascota_nombre} del ${formatearFechaHora(c.inicio)}? Esto no se puede deshacer.`)) return;
        try {
            await conBotonOcupado(boton, () => llamar(`/citas/${c.id}/`, { metodo: "DELETE" }));
            mostrarExito("Se guardó correctamente. La cita fue eliminada.");
            await cargar({ reiniciar: true });
        } catch (error) {
            mostrarError(error);
        }
    }

    // ------------------------------------------------------------
    // PEDIR CITA
    // ------------------------------------------------------------
    function llenarSelect(select, filas, texto) {
        select.replaceChildren(...filas.map((f) => crear("option", { value: f.id }, texto(f))));
    }

    async function abrirFormulario() {
        formulario.reset();
        limpiarErroresDeCampos(formulario);
        selectHora.replaceChildren(crear("option", { value: "" }, "Primero elige veterinario/a y fecha"));
        try {
            const [mascotas, profesionales] = await Promise.all([
                traerTodos("/mascotas/?activa=true"), traerTodos("/profesionales/?activo=true"),
            ]);
            if (!mascotas.length) { mostrarMensaje("error", "No hay mascotas activas para pedir una cita."); return; }
            llenarSelect(document.getElementById("mascota"), mascotas, (m) => rol === "TUTOR" ? m.nombre : `${m.nombre} (${m.tutor_nombre})`);
            llenarSelect(document.getElementById("profesional"), profesionales, (p) => `${p.nombre} · ${p.especialidad}`);
        } catch (error) {
            mostrarError(error);
            return;
        }
        // no se puede elegir una fecha anterior a hoy
        const hoy = new Date();
        formulario.elements.fecha.min = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, "0")}-${String(hoy.getDate()).padStart(2, "0")}`;
        dialogo.showModal();
    }

    // Al cambiar veterinario o fecha, se piden a la API los horarios que siguen libres.
    async function cargarHorarios() {
        const profesional = formulario.elements.profesional.value;
        const fecha = formulario.elements.fecha.value;
        horarios = [];
        if (!profesional || !fecha) return;
        selectHora.replaceChildren(crear("option", { value: "" }, "Buscando horarios…"));
        try {
            const bloques = await llamar(`/profesionales/${profesional}/horarios/?fecha=${fecha}`);
            horarios = bloques.filter((b) => b.estado === "LIBRE");
            selectHora.replaceChildren(
                crear("option", { value: "" }, horarios.length ? "Elige una hora" : "No hay horas libres ese día"),
                ...horarios.map((b, i) => crear("option", { value: i }, `${b.hora_inicio} a ${b.hora_fin}`)),
            );
        } catch (error) {
            selectHora.replaceChildren(crear("option", { value: "" }, "No se pudieron cargar las horas"));
            mostrarError(error);
        }
    }
    formulario.elements.profesional.addEventListener("change", () => cargarHorarios().catch(mostrarError));
    formulario.elements.fecha.addEventListener("change", () => cargarHorarios().catch(mostrarError));

    botonPedir.addEventListener("click", () => abrirFormulario().catch(mostrarError));
    document.getElementById("boton-cancelar").addEventListener("click", () => dialogo.close());

    formulario.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        limpiarErroresDeCampos(formulario);
        const bloque = horarios[Number(selectHora.value)];
        if (!bloque || selectHora.value === "") {
            formulario.querySelector('[data-error="inicio"]').textContent = "Elige una hora disponible.";
            return;
        }
        const cuerpo = {
            mascota: Number(formulario.elements.mascota.value),
            profesional: Number(formulario.elements.profesional.value),
            inicio: bloque.inicio,                // ya trae la zona horaria de Chile
            motivo: formulario.elements.motivo.value.trim(),
        };
        const boton = document.getElementById("boton-guardar");
        try {
            await conBotonOcupado(boton, () => llamar("/citas/", { metodo: "POST", json: cuerpo }));
            dialogo.close();
            mostrarExito(`Se guardó correctamente. Tu cita quedó para el ${formatearFechaHora(bloque.inicio)}.`);
            await cargar({ reiniciar: true });
        } catch (error) {
            mostrarErroresDeCampos(formulario, error);
            // errores sin campo (por ejemplo "ya tiene una cita a esa hora") se muestran bajo la hora
            if (!Object.keys(error.campos || {}).length) formulario.querySelector('[data-error="inicio"]').textContent = error.mensaje;
            if (error.estado === 401) { dialogo.close(); mostrarError(error); }
        }
    });

    cargar({ reiniciar: true }).catch(mostrarError);
})();
