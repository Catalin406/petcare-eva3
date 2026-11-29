# ============================================================
# CORE/TEST_CLIENTES_API_ARCHIVOS.PY / SUBIR ARCHIVOS POR LA API (MULTIPART) EN MODO DISCO
# La API acepta la foto de la mascota y el adjunto del examen, y devuelve una dirección de
# solo lectura (foto_url / archivo_url), nunca una ruta de /media/.
# ============================================================
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from django.utils import timezone

from clinica import servicios as servicios_clinica
from usuarios.models import Rol

from .fabricas import CLAVE, PNG_1X1, crear_mascota, crear_profesional, crear_tutor, crear_usuario


class SubirArchivosPorApiTests(TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, ignore_errors=True)
        cfg = override_settings(ARCHIVOS_PRIVADOS_ROOT=Path(self.carpeta))
        cfg.enable()
        self.addCleanup(cfg.disable)
        self.recep = crear_usuario("recep", Rol.RECEPCIONISTA)
        self.prof = crear_profesional("vet1")
        self.tutor = crear_tutor("ana", "12345678")
        self.mascota = crear_mascota(self.tutor, "Luna")

    def cab(self, usuario):
        r = self.client.post("/api/auth/token/", {"username": usuario.username, "password": CLAVE}, content_type="application/json")
        return {"HTTP_AUTHORIZATION": f"Bearer {r.json()['access']}"}

    def png(self, nombre="luna.png"):
        return SimpleUploadedFile(nombre, PNG_1X1, content_type="image/png")

    def test_crear_mascota_con_foto_multipart(self):
        r = self.client.post("/api/mascotas/", {
            "tutor": self.tutor.pk, "nombre": "Rocky", "especie": "PERRO", "sexo": "MACHO",
            "fecha_nacimiento": "2022-03-01", "foto": self.png("rocky.png"),
        }, **self.cab(self.recep))
        self.assertEqual(r.status_code, 201, r.content)
        datos = r.json()
        self.assertTrue(datos["activa"], "sin enviar 'activa' en el formulario, la mascota debe quedar activa")
        self.assertNotIn("foto", datos)                       # el archivo no se devuelve: solo su dirección
        self.assertRegex(datos["foto_url"], r"/api/mascotas/\d+/foto/$")
        self.assertNotIn("/media/", datos["foto_url"])
        self.assertTrue(Path(self.carpeta, "mascotas").is_dir())

    def test_editar_la_foto_con_patch(self):
        self.assertIsNone(self.client.get(f"/api/mascotas/{self.mascota.pk}/", **self.cab(self.recep)).json()["foto_url"])
        # El cliente de pruebas solo arma multipart en POST: para PATCH se arma el cuerpo a mano (como hace fetch).
        cuerpo = encode_multipart(BOUNDARY, {"foto": self.png(), "color_senas": "Dorada"})
        r = self.client.patch(
            f"/api/mascotas/{self.mascota.pk}/", cuerpo, content_type=MULTIPART_CONTENT, **self.cab(self.recep)
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["foto_url"].endswith(f"/api/mascotas/{self.mascota.pk}/foto/"))
        self.assertEqual(r.json()["color_senas"], "Dorada")

    def test_foto_con_extension_no_permitida_se_rechaza(self):
        r = self.client.post("/api/mascotas/", {
            "tutor": self.tutor.pk, "nombre": "Malo", "especie": "PERRO", "sexo": "MACHO",
            "fecha_nacimiento": "2022-03-01", "foto": SimpleUploadedFile("virus.exe", b"MZ"),
        }, **self.cab(self.recep))
        self.assertEqual(r.status_code, 400)

    def test_el_tutor_no_puede_subir_ni_cambiar_fotos(self):
        r = self.client.post("/api/mascotas/", {"nombre": "X", "foto": self.png()}, **self.cab(self.tutor.usuario))
        self.assertEqual(r.status_code, 403)

    def test_examen_multipart_devuelve_archivo_url_de_solo_lectura(self):
        atencion = servicios_clinica.registrar_atencion(
            veterinario=self.prof, ficha=self.mascota.ficha, datos={"anamnesis": "a", "diagnostico": "d"}
        )
        r = self.client.post("/api/examenes/", {
            "atencion": atencion.pk, "tipo": "Eco", "fecha": str(timezone.localdate()),
            "archivo": SimpleUploadedFile("eco.pdf", b"%PDF-1.4 x", content_type="application/pdf"),
        }, **self.cab(self.prof.usuario))
        self.assertEqual(r.status_code, 201, r.content)
        self.assertRegex(r.json()["archivo_url"], r"/api/examenes/\d+/archivo/$")
        self.assertNotIn("archivo", r.json())
