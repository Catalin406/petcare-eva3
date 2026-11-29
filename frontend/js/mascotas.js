// ============================================================
// MASCOTAS.JS / LISTA, BUSCADOR Y ALTA / EDICIÓN / BAJA DE MASCOTAS
// Cada cambio termina con "Se guardó correctamente" y la lista se vuelve a pedir
// a la API: lo que ves en pantalla es lo que quedó guardado en la base de datos.
// ============================================================
"use strict";

(function () {
    if (!requerirSesion("mascotas")) return;
    dibujarCabecera("mascotas");

    const rol = Sesion.rol();
    const puedeEscribir = Permisos.escribirMascotas(rol);   // solo administrador y recepción

    const lista = document.getElementById("lista");
    const vacio = document.getElementById("vacio");
    const botonMas = document.getElementById("boton-mas");
    const botonAgregar = document.getElementById("boton-agregar");
    const dialogo = document.getElementById("dialogo");
    const formulario = document.getElementById("formulario");
    const campoTutor = document.getElementById("campo-tutor");
    const selectTutor = document.getElementById("tutor");

    let busqueda = "";
    let pagina = 1;
    let editando = null;      // la mascota que se está corrigiendo (null = agregando)

    document.getElementById("subtitulo").textContent = puedeEscribir
        ? "Busca, agrega, corrige o elimina mascotas."
        : rol === "TUTOR" ? "Aquí ves a tus mascotas." : "Aquí ves a los pacientes de la clínica.";
    if (rol === "TUTOR") document.querySelector("h1").textContent = "Mis mascotas";
    botonAgregar.hidden = !puedeEscribir;

    // ------------------------------------------------------------
    // LISTA
    // ------------------------------------------------------------
    function tarjeta(m) {
        const foto = crear("div", { class: "sin-foto", "aria-hidden": "true" }, "🐾");
        const datos = crear("div", { class: "datos" },
            crear("h2", {}, m.nombre),
            crear("div", {}, `${etiquetaEspecie(m.especie)} · ${m.edad}`),
            rol === "TUTOR" ? null : crear("div", { class: "subtitulo" }, `Dueño/a: ${m.tutor_nombre}`),
            m.activa ? null : crear("span", { class: "etiqueta etiqueta-inactiva" }, "Inactiva"),
        );
        const cuerpo = crear("div", { class: "mascota" }, foto, datos);
        if (m.foto_url) {
            const img = crear("img", { alt: `Foto de ${m.nombre}`, width: 72, height: 72 });
            cargarFoto(img, m.foto_url).catch(mostrarError);
            img.addEventListener("load", () => foto.replaceWith(img));
        }

        const tarjetaMascota = crear("article", { class: "tarjeta" }, cuerpo);
        if (puedeEscribir) {
            const editar = crear("button", { type: "button", class: "boton boton-claro" }, "Editar");
            const eliminar = crear("button", { type: "button", class: "boton boton-peligro" }, "Eliminar");
            editar.addEventListener("click", () => abrirFormulario(m).catch(mostrarError));
            eliminar.addEventListener("click", () => eliminarMascota(m, eliminar).catch(mostrarError));
            tarjetaMascota.append(crear("div", { class: "acciones" }, editar, eliminar));
        }
        return tarjetaMascota;
    }

    function etiquetaEspecie(valor) {
        const opcion = document.querySelector(`#especie option[value="${valor}"]`);
        return opcion ? opcion.textContent : valor;
    }

    async function cargar({ reiniciar }) {
        if (reiniciar) { pagina = 1; lista.replaceChildren(); }
        const parametros = new URLSearchParams({ page: pagina });
        if (busqueda) parametros.set("search", busqueda);
        try {
            const datos = await llamar(`/mascotas/?${parametros}`);
            datos.results.forEach((m) => lista.append(tarjeta(m)));
            botonMas.hidden = !datos.next;
            const sinNada = lista.children.length === 0;
            vacio.hidden = !sinNada;
            if (sinNada) {
                vacio.textContent = busqueda
                    ? "No encontramos mascotas con ese nombre. Prueba con otra búsqueda."
                    : puedeEscribir ? "Aún no hay mascotas. Pulsa «Agregar mascota»."
                        : "Aún no hay mascotas para mostrar.";
            }
        } catch (error) {
            mostrarError(error);
        }
    }

    document.getElementById("buscador").addEventListener("submit", (evento) => {
        evento.preventDefault();
        busqueda = document.getElementById("texto-busqueda").value.trim();
        cargar({ reiniciar: true }).catch(mostrarError);
    });
    botonMas.addEventListener("click", () => { pagina += 1; cargar({ reiniciar: false }).catch(mostrarError); });

    // ------------------------------------------------------------
    // AGREGAR / EDITAR
    // ------------------------------------------------------------
    async function llenarDuenos() {
        if (selectTutor.options.length) return;
        const tutores = await traerTodos("/tutores/");
        tutores.forEach((t) => selectTutor.append(
            crear("option", { value: t.id }, `${t.first_name} ${t.last_name} (${t.rut})`)));
    }

    async function abrirFormulario(mascota) {
        editando = mascota;
        formulario.reset();
        limpiarErroresDeCampos(formulario);
        document.getElementById("titulo-dialogo").textContent = mascota ? `Corregir a ${mascota.nombre}` : "Agregar mascota";
        campoTutor.hidden = Boolean(mascota);             // el dueño solo se elige al agregar
        if (mascota) {
            formulario.elements.nombre.value = mascota.nombre;
            formulario.elements.especie.value = mascota.especie;
            formulario.elements.sexo.value = mascota.sexo;
            formulario.elements.fecha_nacimiento.value = mascota.fecha_nacimiento;
        } else {
            try { await llenarDuenos(); } catch (error) { mostrarError(error); return; }
        }
        dialogo.showModal();
    }

    botonAgregar.addEventListener("click", () => abrirFormulario(null).catch(mostrarError));
    document.getElementById("boton-cancelar").addEventListener("click", () => dialogo.close());

    formulario.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        limpiarErroresDeCampos(formulario);
        const datos = new FormData();
        ["nombre", "especie", "sexo", "fecha_nacimiento"].forEach((c) => datos.append(c, formulario.elements[c].value));
        if (!editando) datos.append("tutor", selectTutor.value);
        const archivo = formulario.elements.foto.files[0];
        if (archivo) datos.append("foto", archivo);

        const boton = document.getElementById("boton-guardar");
        try {
            await conBotonOcupado(boton, () => editando
                ? llamar(`/mascotas/${editando.id}/`, { metodo: "PATCH", formulario: datos })
                : llamar("/mascotas/", { metodo: "POST", formulario: datos }));
            dialogo.close();
            mostrarExito(editando ? "Se guardó correctamente. La mascota quedó corregida." : "Se guardó correctamente. La mascota quedó agregada.");
            await cargar({ reiniciar: true });
        } catch (error) {
            mostrarErroresDeCampos(formulario, error);       // el error de cada campo, debajo de su casilla
            if (!Object.keys(error.campos || {}).length) { dialogo.close(); mostrarError(error); }
        }
    });

    // ------------------------------------------------------------
    // ELIMINAR (si tiene historial, el servidor la desactiva en vez de borrarla)
    // ------------------------------------------------------------
    async function eliminarMascota(m, boton) {
        if (!window.confirm(`¿Eliminar a ${m.nombre}? Si ya tiene historial, solo quedará inactiva.`)) return;
        try {
            const respuesta = await conBotonOcupado(boton, () => llamar(`/mascotas/${m.id}/`, { metodo: "DELETE" }));
            mostrarExito(respuesta && respuesta.resultado === "desactivada"
                ? "Se guardó correctamente. Como tiene historial, la mascota quedó inactiva (no se borró)."
                : "Se guardó correctamente. La mascota fue eliminada.");
            await cargar({ reiniciar: true });
        } catch (error) {
            mostrarError(error);
        }
    }

    cargar({ reiniciar: true }).catch(mostrarError);
})();
