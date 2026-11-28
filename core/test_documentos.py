# ============================================================
# CORE/TEST_DOCUMENTOS.PY / LOS DOCUMENTOS Y LOS ARCHIVOS DE DESPLIEGUE DICEN LA VERDAD
# Si alguien cambia una tabla, un usuario de demostración o una variable de entorno,
# estas pruebas avisan que la documentación quedó desactualizada.
# ============================================================
import re
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.test import SimpleTestCase, TestCase

from .management.commands import seed_data

BASE = Path(settings.BASE_DIR)


def leer(ruta):
    return (BASE / ruta).read_text(encoding="utf-8")


class ReadmeTests(SimpleTestCase):
    def test_no_hay_ip_publica_suelta(self):
        ips = re.findall(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", leer("README.md"))
        # 127.0.0.1 es la dirección del propio computador (ALLOWED_HOSTS), no una IP pública
        self.assertEqual([ip for ip in ips if ip not in ("127.0.0.1", "0.0.0.0")], [], "IP pública en texto suelto")
        self.assertNotIn("54.152.231.63", leer("README.md"))

    def test_describe_la_arquitectura_y_tiene_indice(self):
        r = leer("README.md")
        for pieza in ("EC2 del FRONTEND", "API Gateway", "EC2 del BACKEND", "RDS PostgreSQL", "S3 privado", "CloudWatch"):
            self.assertIn(pieza, r, pieza)
        self.assertIn("Índice de documentos", r)

    def test_los_enlaces_del_indice_apuntan_a_archivos_que_existen(self):
        r = leer("README.md")
        for destino in re.findall(r"\]\(((?:docs/|deploy/)?[A-Za-z_./-]+?\.(?:md|properties)|deploy/)\)", r):
            self.assertTrue((BASE / destino).exists(), destino)

    def test_documenta_las_variables_nuevas(self):
        r = leer("README.md")
        for variable in ("DB_SSLMODE", "USAR_S3", "AWS_STORAGE_BUCKET_NAME", "AWS_S3_REGION_NAME", "CORS_ALLOWED_ORIGINS"):
            self.assertIn(f"`{variable}`", r, variable)


class EnvEjemploTests(SimpleTestCase):
    def test_env_example_documenta_las_variables_nuevas_con_comentarios(self):
        e = leer(".env.example")
        for variable in ("DB_SSLMODE", "USAR_S3", "AWS_STORAGE_BUCKET_NAME", "CORS_ALLOWED_ORIGINS"):
            self.assertIn(variable, e)
        self.assertIn("http://localhost:5500", e)
        self.assertRegex(e, r"(?i)vac[ií]a")  # sigue explicando la trampa de decouple
        self.assertNotRegex(e, r"(?m)^(AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY)")

    def test_env_de_produccion_de_ejemplo(self):
        e = leer("deploy/env.produccion.ejemplo")
        for linea in (
            "DB_HOST=petcare-db.cp0ekwamk4m9.us-east-1.rds.amazonaws.com", "DB_SSLMODE=require", "USAR_S3=True",
            "AWS_STORAGE_BUCKET_NAME=petcare-eva4-catalina-2026", "AWS_S3_REGION_NAME=us-east-1", "DEBUG=False",
            "DETRAS_DE_PROXY_HTTPS=True",
        ):
            self.assertIn(linea, e)
        self.assertNotRegex(e, r"(?m)^CORS_ALLOWED_ORIGINS=")      # en producción la maneja la API Gateway
        self.assertNotRegex(e, r"(?m)^AWS_(ACCESS|SECRET)")
        self.assertNotRegex(e, r"(?m)^\w+=\s*$", "ninguna variable vacía")


class NginxFrontendTests(SimpleTestCase):
    def test_solo_archivos_estaticos_sin_proxy(self):
        n = leer("deploy/nginx-frontend.conf")
        self.assertIn("root /var/www/petcare-frontend;", n)
        self.assertNotIn("proxy_pass", n)
        self.assertNotIn("include proxy_params", n)
        self.assertIn("try_files", n)
        self.assertIn("deny all", n)  # no entrega archivos ocultos

    def test_cabeceras_de_seguridad_y_csp_hacia_la_api_gateway_y_s3(self):
        n = leer("deploy/nginx-frontend.conf")
        for cabecera in ("X-Content-Type-Options", "X-Frame-Options", "Content-Security-Policy"):
            self.assertIn(cabecera, n)
        self.assertIn("https://g2abjxyyz9.execute-api.us-east-1.amazonaws.com", n)
        self.assertIn("petcare-eva4-catalina-2026.s3.amazonaws.com", n)
        self.assertIn("script-src 'self'", n)

    def test_el_nginx_del_backend_sigue_negando_media_y_archivos_privados(self):
        n = leer("deploy/nginx-petcare.conf")
        self.assertIn("include proxy_params;", n)
        self.assertIn("/archivos_privados/", n)
        self.assertIn("/media/", n)


class DespliegueTests(SimpleTestCase):
    def test_los_pasos_del_backend_y_del_frontend(self):
        d = leer("docs/DESPLIEGUE_EVA4.md")
        for comando in ("git pull", "python manage.py migrate", "python manage.py seed_data", "sudo systemctl restart gunicorn-petcare",
                        "sudo nginx -t", "nginx-frontend.conf", "/var/www/petcare-frontend", "CORS"):
            self.assertIn(comando, d, comando)
        self.assertIn("DB_SSLMODE=require", d)
        self.assertIn("USAR_S3=True", d)

    def test_no_hay_claves_ni_ip_en_los_documentos_nuevos(self):
        for ruta in ("docs/DESPLIEGUE_EVA4.md", "docs/GUIA_DE_USO.md", "docs/HALLAZGOS_SAST.md", "sonar-project.properties"):
            texto = leer(ruta)
            self.assertNotRegex(texto, r"AKIA[0-9A-Z]{16}", f"clave de acceso de AWS en {ruta}")
            self.assertNotRegex(texto, r"sqp_[0-9a-f]{20,}", f"token de Sonar en {ruta}")
            self.assertNotIn("54.152.231.63", texto, ruta)


class SonarTests(SimpleTestCase):
    def test_configuracion_basica(self):
        s = leer("sonar-project.properties")
        self.assertIn("sonar.projectKey=", s)
        self.assertIn("sonar.sources=.", s)
        exclusiones = next(l for l in s.splitlines() if l.startswith("sonar.exclusions="))
        for patron in ("**/migrations/**", ".venv/**", "staticfiles/**"):
            self.assertIn(patron, exclusiones)
        self.assertNotRegex(s, r"(?m)^sonar\.(token|login|password)\s*=\s*\S")  # sin credenciales


class GuiaDeUsoTests(TestCase):
    """La guía incluye comandos psql exactos: las tablas y columnas deben existir de verdad."""

    def test_las_consultas_sql_de_la_guia_usan_tablas_y_columnas_reales(self):
        guia = leer("docs/GUIA_DE_USO.md")
        consultas = re.findall(r"SELECT (.+?) FROM (\w+)", guia)
        propias = [(c, t) for c, t in consultas if t != "pg_stat_ssl"]
        self.assertGreaterEqual(len(propias), 3)
        with connection.cursor() as cursor:
            for columnas, tabla in propias:
                existentes = {c.name for c in connection.introspection.get_table_description(cursor, tabla)}
                for columna in (c.strip() for c in columnas.split(",")):
                    self.assertIn(columna, existentes, f"{tabla}.{columna}")
        # y las consultas completas se pueden ejecutar tal cual
        with connection.cursor() as cursor:
            for sql in re.findall(r"^(SELECT id, .+?;)$", guia, re.M):
                cursor.execute(sql.rstrip(";"))

    def test_los_usuarios_de_demostracion_coinciden_con_seed_data(self):
        guia = leer("docs/GUIA_DE_USO.md")
        esperados = {
            "admin": seed_data.CLAVE_ADMIN, "recepcion": seed_data.CLAVE_RECEPCION,
            "dra.munoz": seed_data.CLAVE_VETERINARIO, "dr.fuentes": seed_data.CLAVE_VETERINARIO,
            "carolina.rojas": seed_data.CLAVE_TUTOR, "felipe.araya": seed_data.CLAVE_TUTOR, "daniela.soto": seed_data.CLAVE_TUTOR,
        }
        for usuario, clave in esperados.items():
            self.assertIn(f"`{usuario}` | `{clave}`", guia, usuario)

    def test_tiene_diez_pasos_y_muestra_el_comando_de_hash(self):
        guia = leer("docs/GUIA_DE_USO.md")
        self.assertEqual(len(re.findall(r"^### Paso \d+", guia, re.M)), 10)
        self.assertIn("python manage.py mostrar_hash", guia)
        self.assertIn("Se guardó correctamente", guia)


class HallazgosSastTests(SimpleTestCase):
    def test_justifica_lo_que_no_se_corrige(self):
        h = leer("docs/HALLAZGOS_SAST.md")
        for texto in ("bandit -r . -x ./venv,./.venv,./tests", "check --deploy", "falso positivo", "B105", "B603", "SonarQube"):
            self.assertIn(texto, h, texto)
