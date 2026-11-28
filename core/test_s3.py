# ============================================================
# CORE/TEST_S3.PY / ARCHIVOS PRIVADOS EN S3 (SIN CONECTARSE A AWS)
# No se usa internet ni claves: se comprueba la configuración del almacenamiento
# y que, con USAR_S3=True, se siga revisando login y permisos ANTES de redirigir
# a la dirección prefirmada. La dirección de S3 se simula.
# ============================================================
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from clinica import servicios as servicios_clinica
from usuarios.models import Rol

from .archivos import AlmacenamientoPrivado, almacenamiento_privado, entregar_archivo
from .fabricas import CLAVE, PNG_1X1, crear_mascota, crear_profesional, crear_tutor, crear_usuario

BASE = Path(settings.BASE_DIR)
URL_FIRMADA = (
    "https://petcare-eva4-catalina-2026.s3.amazonaws.com/mascotas/luna.png"
    "?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Expires=300&X-Amz-Signature=firma-de-prueba"
)


class ConfiguracionS3Tests(SimpleTestCase):
    @override_settings(USAR_S3=False)
    def test_por_defecto_se_guarda_en_disco(self):
        self.assertIsInstance(almacenamiento_privado(), AlmacenamientoPrivado)

    @override_settings(USAR_S3=True, AWS_STORAGE_BUCKET_NAME="bucket-de-prueba", AWS_S3_REGION_NAME="us-east-1")
    def test_con_s3_las_opciones_de_seguridad_estan_puestas(self):
        s = almacenamiento_privado()
        self.assertEqual(type(s).__name__, "S3Storage")
        self.assertEqual(s.bucket_name, "bucket-de-prueba")
        self.assertEqual(s.region_name, "us-east-1")
        self.assertIsNone(s.default_acl, "sin ACL públicas")
        self.assertTrue(s.querystring_auth, "direcciones prefirmadas")
        self.assertEqual(s.querystring_expire, 300, "vencen a los 5 minutos")
        self.assertEqual(s.signature_version, "s3v4")
        self.assertFalse(s.file_overwrite, "no pisa archivos con el mismo nombre")
        self.assertFalse(getattr(s, "access_key", None) or getattr(s, "secret_key", None), "sin claves de acceso en el código")

    def test_valores_de_seguridad_en_settings(self):
        self.assertFalse(settings.USAR_S3)  # por defecto, desarrollo y pruebas usan disco
        self.assertIsNone(settings.AWS_DEFAULT_ACL)
        self.assertTrue(settings.AWS_QUERYSTRING_AUTH)
        self.assertEqual(settings.AWS_QUERYSTRING_EXPIRE, 300)
        self.assertEqual(settings.AWS_S3_SIGNATURE_VERSION, "s3v4")
        self.assertFalse(settings.AWS_S3_FILE_OVERWRITE)

    def test_no_hay_claves_de_acceso_en_la_configuracion_ni_en_el_codigo(self):
        for nombre in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_S3_ACCESS_KEY_ID", "AWS_S3_SECRET_ACCESS_KEY"):
            self.assertFalse(hasattr(settings, nombre), nombre)
        for ruta in list(BASE.glob("*/*.py")) + [BASE / "config" / "settings.py"]:
            if "test" in ruta.name or ".venv" in str(ruta):
                continue
            texto = ruta.read_text(encoding="utf-8")
            self.assertNotIn("AKIA", texto, ruta.name)  # prefijo de las claves de acceso de AWS
            self.assertNotIn("aws_secret_access_key", texto.lower(), ruta.name)

    def test_usar_s3_sin_bucket_no_arranca(self):
        codigo = "import django,os;os.environ['DJANGO_SETTINGS_MODULE']='config.settings';django.setup()"
        r = subprocess.run(
            [sys.executable, "-c", codigo], cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "USAR_S3": "True", "AWS_STORAGE_BUCKET_NAME": "", "PYTHONIOENCODING": "utf-8"},
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("AWS_STORAGE_BUCKET_NAME", r.stderr)


class EntregarArchivoConS3Tests(SimpleTestCase):
    def _campo(self):
        campo = mock.MagicMock()
        campo.__bool__.return_value = True
        campo.name = "mascotas/luna.png"
        campo.storage.url.return_value = URL_FIRMADA
        return campo

    @override_settings(USAR_S3=True)
    def test_redirige_a_la_direccion_prefirmada_sin_leer_el_archivo(self):
        campo = self._campo()
        r = entregar_archivo(campo)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r["Location"], URL_FIRMADA)
        self.assertIn("no-store", r["Cache-Control"])
        campo.open.assert_not_called()  # no se descarga a la EC2

    @override_settings(USAR_S3=True)
    def test_la_descarga_pide_content_disposition_attachment(self):
        campo = self._campo()
        entregar_archivo(campo, descargar=True)
        parametros = campo.storage.url.call_args.kwargs["parameters"]
        self.assertIn("attachment", parametros["ResponseContentDisposition"])
        self.assertIn("luna.png", parametros["ResponseContentDisposition"])

    @override_settings(USAR_S3=True)
    def test_sin_archivo_da_404(self):
        from django.http import Http404

        vacio = mock.MagicMock()
        vacio.__bool__.return_value = False
        with self.assertRaises(Http404):
            entregar_archivo(vacio)


@override_settings(USAR_S3=True)
class PermisosConS3Tests(TestCase):
    """Con USAR_S3=True se sigue revisando quién puede ver cada archivo antes de redirigir."""

    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, ignore_errors=True)
        cfg = override_settings(ARCHIVOS_PRIVADOS_ROOT=Path(self.carpeta))
        cfg.enable()
        self.addCleanup(cfg.disable)
        # El archivo se escribe en disco (así funcionan las pruebas); solo la dirección se simula.
        parche = mock.patch.object(AlmacenamientoPrivado, "url", return_value=URL_FIRMADA)
        parche.start()
        self.addCleanup(parche.stop)

        self.admin = crear_usuario("admin", Rol.ADMINISTRADOR)
        self.recep = crear_usuario("recep", Rol.RECEPCIONISTA)
        self.prof = crear_profesional("vet1")
        self.tutor = crear_tutor("ana", "12345678")
        self.otro = crear_tutor("beto", "22222222")
        self.mascota = crear_mascota(self.tutor, "Luna")
        self.mascota.foto.save("luna.png", SimpleUploadedFile("luna.png", PNG_1X1, content_type="image/png"))
        self.atencion = servicios_clinica.registrar_atencion(
            veterinario=self.prof, ficha=self.mascota.ficha, datos={"anamnesis": "a", "diagnostico": "d"},
            examenes=[{"tipo": "Rx", "fecha": timezone.localdate(),
                       "archivo": SimpleUploadedFile("rx.pdf", b"%PDF-1.4 x", content_type="application/pdf")}],
        )
        self.examen = self.atencion.examenes.get()

    def entrar(self, usuario):
        self.client.logout()
        self.client.force_login(usuario)

    def cab(self, usuario):
        r = self.client.post("/api/auth/token/", {"username": usuario.username, "password": CLAVE}, content_type="application/json")
        return {"HTTP_AUTHORIZATION": f"Bearer {r.json()['access']}"}

    def test_web_foto_dueno_recibe_redireccion_y_ajeno_404(self):
        url = reverse("mascota_foto", args=[self.mascota.pk])
        self.entrar(self.tutor.usuario)
        r = self.client.get(url)
        self.assertEqual((r.status_code, r["Location"]), (302, URL_FIRMADA))
        self.entrar(self.otro.usuario)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_web_foto_anonimo_va_al_login_no_a_s3(self):
        self.client.logout()
        r = self.client.get(reverse("mascota_foto", args=[self.mascota.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])
        self.assertNotIn("amazonaws", r["Location"])

    def test_web_examen_recepcion_403_veterinario_redirige(self):
        url = reverse("examen_archivo", args=[self.examen.pk])
        self.entrar(self.recep)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.entrar(self.prof.usuario)
        self.assertEqual(self.client.get(url)["Location"], URL_FIRMADA)
        self.entrar(self.otro.usuario)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_api_entrega_la_direccion_prefirmada_solo_a_quien_puede_ver(self):
        cab = self.cab(self.tutor.usuario)
        datos = self.client.get(f"/api/mascotas/{self.mascota.pk}/", **cab).json()
        self.assertEqual(datos["foto_url"], URL_FIRMADA)
        examen = self.client.get(f"/api/examenes/{self.examen.pk}/", **cab).json()
        self.assertEqual(examen["archivo_url"], URL_FIRMADA)
        # otro tutor: ni siquiera existe para él, así que no recibe ninguna dirección
        cab_otro = self.cab(self.otro.usuario)
        self.assertEqual(self.client.get(f"/api/mascotas/{self.mascota.pk}/", **cab_otro).status_code, 404)
        self.assertEqual(self.client.get(f"/api/examenes/{self.examen.pk}/", **cab_otro).status_code, 404)
        # recepción no tiene acceso a datos clínicos
        self.assertEqual(self.client.get(f"/api/examenes/{self.examen.pk}/", **self.cab(self.recep)).status_code, 403)

    def test_las_acciones_foto_y_archivo_de_la_api_redirigen(self):
        cab = self.cab(self.tutor.usuario)
        self.assertEqual(self.client.get(f"/api/mascotas/{self.mascota.pk}/foto/", **cab)["Location"], URL_FIRMADA)
        self.assertEqual(self.client.get(f"/api/examenes/{self.examen.pk}/archivo/", **cab)["Location"], URL_FIRMADA)
        self.assertEqual(self.client.get(f"/api/mascotas/{self.mascota.pk}/foto/").status_code, 401)
