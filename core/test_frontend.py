# ============================================================
# CORE/TEST_FRONTEND.PY / REGLAS DEL FRONTEND ESTÁTICO (carpeta frontend/)
# El frontend es HTML + CSS + JavaScript simple, sin Node ni build. Estas pruebas
# cuidan que siga siendo simple y seguro cuando alguien lo modifique.
# ============================================================
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

FRONTEND = Path(settings.BASE_DIR) / "frontend"
PAGINAS = ["index.html", "inicio.html", "mascotas.html", "citas.html", "horarios.html"]
GATEWAY = "https://g2abjxyyz9.execute-api.us-east-1.amazonaws.com/api"


def leer(*partes):
    return (FRONTEND.joinpath(*partes)).read_text(encoding="utf-8")


def pantallas_por_rol():
    """Lee PANTALLAS_POR_ROL de comun.js: {rol: [claves de pantalla]}."""
    bloque = re.search(r"const PANTALLAS_POR_ROL = \{(.*?)\n\};", leer("js", "comun.js"), re.S).group(1)
    return {rol: re.findall(r'clave: "(\w+)"', cuerpo)
            for rol, cuerpo in re.findall(r"(\w+): \[(.*?)\n    \],", bloque, re.S)}


class EstructuraTests(SimpleTestCase):
    def test_no_hay_estilos_en_linea_porque_la_csp_los_bloquea(self):
        # La CSP del Nginx del frontend usa style-src 'self' (sin 'unsafe-inline'): todo estilo va en css/estilo.css.
        # Se permite element.style.propiedad = valor, pero no style="...", setAttribute("style") ni cssText.
        archivos = [*PAGINAS, *(f"js/{p.name}" for p in (FRONTEND / "js").glob("*.js"))]
        for archivo in archivos:
            texto = leer(archivo)
            self.assertNotRegex(texto, r"""(?i)style\s*=\s*["']""", f"atributo style en {archivo}")
            self.assertNotRegex(texto, r"""(?i)["']?style["']?\s*:\s*["']""", f"style generado por JavaScript en {archivo}")
            self.assertNotRegex(texto, r"""setAttribute\(\s*["']style["']""", archivo)
            self.assertNotIn("cssText", texto, archivo)
            self.assertNotIn("<style", texto, archivo)
            self.assertNotIn("innerHTML", texto, archivo)
        self.assertNotIn("unsafe-inline", (FRONTEND.parent / "deploy" / "nginx-frontend.conf").read_text(encoding="utf-8"))

    def test_hay_exactamente_cinco_paginas(self):
        self.assertEqual(sorted(p.name for p in FRONTEND.glob("*.html")), sorted(PAGINAS))

    def test_config_tiene_una_unica_constante_con_la_api_gateway(self):
        sin_comentarios = "\n".join(l for l in leer("config.js").splitlines() if not l.strip().startswith("//"))
        self.assertEqual(re.findall(r"\bconst\s+(\w+)\s*=", sin_comentarios), ["API_BASE"])
        self.assertIn(f'const API_BASE = "{GATEWAY}";', sin_comentarios)

    def test_la_direccion_de_la_api_solo_se_define_en_config(self):
        for archivo in FRONTEND.rglob("*.js"):
            if archivo.name == "config.js":
                continue
            self.assertNotIn("execute-api", archivo.read_text(encoding="utf-8"), archivo.name)

    def test_el_menu_tiene_maximo_tres_opciones_y_hay_cerrar_sesion(self):
        comun = leer("js", "comun.js")
        for rol, pantallas in pantallas_por_rol().items():
            self.assertLessEqual(len(pantallas), 3, rol)
        self.assertIn("pantallasDelRol(datos.rol)", comun)   # el menú sale del mapa, no de una lista fija
        self.assertIn("Cerrar sesión", comun)
        for pagina in PAGINAS[1:]:  # todas menos el ingreso
            self.assertIn('id="cabecera"', leer(pagina), pagina)

    def test_cada_pagina_lleva_el_nombre_de_la_alumna_en_el_pie(self):
        for pagina in PAGINAS:
            self.assertIn("Catalina Quezada Sanzana", leer(pagina), pagina)

    def test_sin_librerias_ni_frameworks_externos(self):
        for pagina in PAGINAS:
            html = leer(pagina)
            self.assertNotRegex(html, r'<script[^>]+src="https?://', pagina)
            self.assertNotRegex(html, r'<link[^>]+href="https?://', pagina)
            self.assertNotIn("fonts.googleapis", html)
        for archivo in FRONTEND.rglob("*.js"):
            texto = archivo.read_text(encoding="utf-8")
            self.assertNotRegex(texto, r"\b(import|require)\s*[(\"']", archivo.name)

    def test_no_se_arma_html_con_texto_de_la_base_de_datos(self):
        for archivo in FRONTEND.rglob("*.js"):
            texto = archivo.read_text(encoding="utf-8")
            for peligroso in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
                self.assertNotIn(peligroso, texto, f"{archivo.name} usa {peligroso}")

    def test_el_token_se_guarda_en_session_storage_y_no_en_local_storage(self):
        api = leer("js", "api.js")
        self.assertIn("sessionStorage", api)
        for archivo in FRONTEND.rglob("*.js"):
            self.assertNotIn("localStorage", archivo.read_text(encoding="utf-8"), archivo.name)


class MensajesYComportamientoTests(SimpleTestCase):
    def test_mensajes_claros_para_cada_error(self):
        api = leer("js", "api.js")
        for frase in (
            "Tu sesión terminó, inicia sesión otra vez.",
            "No tienes permiso para hacer esto.",
            "Estás haciendo demasiadas solicitudes, espera unos segundos.",
            "No se pudo conectar con el servidor",
            "Usuario o contraseña incorrectos.",
        ):
            self.assertIn(frase, api)
        for codigo in ("401", "403", "429"):
            self.assertIn(f"estado === {codigo}", api)

    def test_cada_accion_que_modifica_muestra_exito_y_actualiza_la_lista(self):
        for archivo in ("mascotas.js", "citas.js"):
            texto = leer("js", archivo)
            self.assertGreaterEqual(texto.count("mostrarExito("), 2, archivo)
            self.assertGreaterEqual(texto.count("cargar({ reiniciar: true })"), 3, archivo)
        self.assertIn("Se guardó correctamente", leer("js", "comun.js"))

    def test_los_botones_de_escritura_dependen_del_rol(self):
        api, mascotas, citas = leer("js", "api.js"), leer("js", "mascotas.js"), leer("js", "citas.js")
        self.assertIn('escribirMascotas: (rol) => ["ADMINISTRADOR", "RECEPCIONISTA"]', api)
        self.assertIn("botonAgregar.hidden = !puedeEscribir", mascotas)
        self.assertIn("if (puedeEscribir)", mascotas)
        self.assertIn("botonPedir.hidden = !puedePedir", citas)
        self.assertIn("activa && puedeCancelar", citas)

    def test_la_lista_de_mascotas_trae_todas_las_paginas_de_la_api_gateway(self):
        # No se sigue el "next" de la API (apuntaría al servidor, no a la API Gateway): se pide ?page=N.
        api = leer("js", "api.js")
        self.assertIn("page=${pagina}", api)

    def test_los_estados_vacios_explican_que_hacer(self):
        self.assertIn("Aún no hay mascotas. Pulsa «Agregar mascota».", leer("js", "mascotas.js"))
        self.assertIn("Aún no hay citas. Pulsa «Pedir cita».", leer("js", "citas.js"))

    def test_las_reglas_se_envian_al_servidor_no_se_deciden_en_el_navegador(self):
        citas = leer("js", "citas.js")
        self.assertIn("/horarios/?fecha=", citas)   # los horarios libres los calcula la API
        self.assertIn("/cancelar/", citas)          # cancelar pasa por la regla de anticipación del servidor


class DisenoTests(SimpleTestCase):
    def test_paleta_tipografia_y_botones_grandes(self):
        css = leer("css", "estilo.css").lower()
        for color in ("#2f8f83", "#f28c38", "#fff8ee", "#4a3728", "#dceff2", "#3e9e5a", "#d64545"):
            self.assertIn(color, css, color)
        self.assertIn("font-size: 18px", css)
        self.assertIn("min-height: 44px", css)
        self.assertIn("system-ui", css)
        self.assertIn("animation: none", css)
        self.assertIn("transition: none", css)
        for rosado in ("#f4a7b9", "#fbd3dd", "#c9627d", "#fff4f7"):
            self.assertNotIn(rosado, css)

    def test_se_ve_bien_en_el_celular(self):
        self.assertIn("name=\"viewport\"", leer("index.html"))
        self.assertIn("@media (max-width:", leer("css", "estilo.css"))

    def test_todos_los_campos_tienen_etiqueta(self):
        for pagina in PAGINAS:
            html = leer(pagina)
            ids = set(re.findall(r'<(?:input|select)[^>]*\bid="([^"]+)"', html))
            etiquetados = set(re.findall(r'<label[^>]*\bfor="([^"]+)"', html))
            ocultos = set(re.findall(r'<input[^>]*type="hidden"[^>]*\bid="([^"]+)"', html))
            self.assertEqual(ids - etiquetados - ocultos, set(), pagina)


class RolesEnPantallaTests(SimpleTestCase):
    """Cada rol ve SOLO sus pantallas: un único mapa en comun.js, y cada página lo respeta."""

    def test_mapa_de_pantallas_por_rol(self):
        self.assertEqual(pantallas_por_rol(), {
            "ADMINISTRADOR": ["mascotas", "citas", "horarios"],
            "RECEPCIONISTA": ["mascotas", "citas"],
            "VETERINARIO": ["mascotas", "citas"],
            "TUTOR": ["mascotas", "citas"],
        })

    def test_solo_el_administrador_ve_horarios(self):
        for rol, pantallas in pantallas_por_rol().items():
            self.assertEqual("horarios" in pantallas, rol == "ADMINISTRADOR", rol)

    def test_el_mapa_existe_una_sola_vez(self):
        for archivo in FRONTEND.rglob("*.js"):
            esperado = 1 if archivo.name == "comun.js" else 0
            self.assertEqual(archivo.read_text(encoding="utf-8").count("const PANTALLAS_POR_ROL"), esperado, archivo.name)

    def test_cada_pagina_protegida_pide_su_pantalla_y_sin_permiso_va_a_inicio(self):
        comun = leer("js", "comun.js")
        self.assertIn('window.location.href = "inicio.html"', comun)
        for clave in ("mascotas", "citas", "horarios"):
            self.assertIn(f'requerirSesion("{clave}")', leer("js", f"{clave}.js"), clave)
            self.assertIn(f'dibujarCabecera("{clave}")', leer("js", f"{clave}.js"), clave)
            self.assertIn(f'enlace: "{clave}.html"', comun)

    def test_el_inicio_dibuja_solo_las_tarjetas_del_rol(self):
        self.assertNotIn("tarjeta-grande", leer("inicio.html"))
        self.assertIn("pantallasDelRol(datos.rol)", leer("js", "inicio.js"))
        self.assertIn("Tu perfil:", leer("js", "inicio.js"))

    def test_botones_que_dependen_del_rol(self):
        api, citas, horarios = leer("js", "api.js"), leer("js", "citas.js"), leer("js", "horarios.js")
        self.assertIn('eliminarCitas: (rol) => rol === "ADMINISTRADOR"', api)
        self.assertIn('editarHorarios: (rol) => rol === "ADMINISTRADOR"', api)
        self.assertIn("if (puedeEliminar)", citas)
        self.assertIn("Permisos.editarHorarios(Sesion.rol())", horarios)

    def test_las_paginas_nuevas_no_tienen_estilos_ni_scripts_en_linea(self):
        html = leer("horarios.html")
        self.assertNotRegex(html, r"(?i)\sstyle\s*=")
        self.assertNotIn("<style", html)
        for guion in re.findall(r"<script([^>]*)>", html):
            self.assertIn("src=", guion)
        self.assertNotRegex(html, r"(?i)\son\w+\s*=")   # sin onclick="..." y similares
