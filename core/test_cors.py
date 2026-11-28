# ============================================================
# CORE/TEST_CORS.PY / CORS SOLO SI EXISTE CORS_ALLOWED_ORIGINS
# En producción CORS lo resuelve la API Gateway: Django no debe agregar encabezados CORS.
# ============================================================
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings

BASE = Path(settings.BASE_DIR)
ORIGEN = "http://localhost:5500"


def settings_con_entorno(entorno):
    """Imprime 'app,middleware' tal como los cargaría Django con esas variables de entorno."""
    codigo = (
        "import django,os;os.environ['DJANGO_SETTINGS_MODULE']='config.settings';django.setup();"
        "from django.conf import settings as s;"
        "print('corsheaders' in s.INSTALLED_APPS, any('corsheaders' in m for m in s.MIDDLEWARE), "
        "s.MIDDLEWARE[0].rsplit('.',1)[-1])"
    )
    r = subprocess.run(
        [sys.executable, "-c", codigo], cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8", **entorno},
    )
    return r.stdout.strip()


class CorsConfiguracionTests(TestCase):
    def test_sin_la_variable_no_se_agrega_cors(self):
        self.assertEqual(settings_con_entorno({"CORS_ALLOWED_ORIGINS": ""}), "False False SecurityMiddleware")

    def test_con_la_variable_se_agrega_cors_al_inicio(self):
        self.assertEqual(settings_con_entorno({"CORS_ALLOWED_ORIGINS": ORIGEN}), "True True CorsMiddleware")

    def test_en_las_pruebas_normales_cors_esta_apagado(self):
        self.assertNotIn("corsheaders", settings.INSTALLED_APPS)

    def test_la_respuesta_normal_no_trae_encabezados_cors(self):
        r = self.client.options("/api/mascotas/", HTTP_ORIGIN=ORIGEN, HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET")
        self.assertNotIn("Access-Control-Allow-Origin", r)


@override_settings(
    CORS_ALLOWED_ORIGINS=[ORIGEN],
    MIDDLEWARE=["corsheaders.middleware.CorsMiddleware", *settings.MIDDLEWARE],
)
class CorsActivoTests(TestCase):
    def test_origen_permitido_recibe_el_encabezado(self):
        r = self.client.options(
            "/api/mascotas/", HTTP_ORIGIN=ORIGEN, HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type",
        )
        self.assertEqual(r["Access-Control-Allow-Origin"], ORIGEN)
        self.assertIn("authorization", r["Access-Control-Allow-Headers"])
        for metodo in ("PATCH", "DELETE", "POST"):
            self.assertIn(metodo, r["Access-Control-Allow-Methods"])

    def test_otro_origen_no_recibe_nada(self):
        r = self.client.options("/api/mascotas/", HTTP_ORIGIN="http://sitio-malicioso.com", HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET")
        self.assertNotIn("Access-Control-Allow-Origin", r)

    def test_cors_no_abre_la_puerta_de_la_api(self):
        # Aun con CORS, sin token la API sigue respondiendo 401.
        self.assertEqual(self.client.get("/api/mascotas/", HTTP_ORIGIN=ORIGEN).status_code, 401)
