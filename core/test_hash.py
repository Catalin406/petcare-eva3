# ============================================================
# CORE/TEST_HASH.PY / LAS CONTRASEÑAS SE GUARDAN CON PBKDF2 (NUNCA EN TEXTO PLANO)
# Para las pruebas rápidas, settings usa MD5; aquí se fuerza PBKDF2 con override_settings
# y se revisa por separado la configuración REAL (la de producción).
# ============================================================
import os
import subprocess
import sys
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from usuarios.models import Rol, Usuario

from .fabricas import CLAVE, crear_usuario

BASE = Path(settings.BASE_DIR)
SOLO_PBKDF2 = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]


class HashDeContrasenasTests(TestCase):
    @override_settings(PASSWORD_HASHERS=SOLO_PBKDF2)
    def test_la_contrasena_guardada_empieza_con_pbkdf2_sha256(self):
        usuario = crear_usuario("ana", Rol.TUTOR)
        usuario.refresh_from_db()
        self.assertTrue(usuario.password.startswith("pbkdf2_sha256$"), usuario.password[:20])
        self.assertNotIn(CLAVE, usuario.password, "la contraseña real no debe aparecer en la base")
        algoritmo, iteraciones, salt, hash_ = usuario.password.split("$")
        self.assertGreaterEqual(int(iteraciones), 600_000)
        self.assertGreaterEqual(len(salt), 12)

    @override_settings(PASSWORD_HASHERS=SOLO_PBKDF2)
    def test_misma_clave_en_dos_usuarios_da_hashes_distintos_por_el_salt(self):
        a, b = crear_usuario("ana", Rol.TUTOR), crear_usuario("beto", Rol.TUTOR)
        self.assertNotEqual(a.password, b.password)
        self.assertNotEqual(a.password.split("$")[2], b.password.split("$")[2])
        self.assertTrue(a.check_password(CLAVE) and b.check_password(CLAVE))

    def test_la_configuracion_real_usa_pbkdf2_primero_y_sin_md5(self):
        codigo = (
            "import django,os;os.environ['DJANGO_SETTINGS_MODULE']='config.settings';django.setup();"
            "from django.conf import settings;print('|'.join(settings.PASSWORD_HASHERS))"
        )
        r = subprocess.run(
            [sys.executable, "-c", codigo], cwd=BASE, capture_output=True, text=True, encoding="utf-8",
            errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        hashers = r.stdout.strip().split("|")
        self.assertTrue(hashers[0].endswith("PBKDF2PasswordHasher"), hashers)
        self.assertFalse(any("MD5" in h for h in hashers), "MD5 no puede estar en la configuración real")

    def test_md5_solo_aparece_dentro_del_bloque_de_pruebas(self):
        texto = (BASE / "config" / "settings.py").read_text(encoding="utf-8")
        self.assertEqual(texto.count("MD5PasswordHasher"), 1)
        self.assertGreater(texto.index("MD5PasswordHasher"), texto.index('if "test" in sys.argv'))


@override_settings(PASSWORD_HASHERS=SOLO_PBKDF2)
class ComandoMostrarHashTests(TestCase):
    def setUp(self):
        self.usuario = crear_usuario("ana", Rol.TUTOR)
        self.usuario.refresh_from_db()

    def _ejecutar(self, *args):
        salida = StringIO()
        call_command("mostrar_hash", *args, stdout=salida)
        return salida.getvalue()

    def test_muestra_algoritmo_iteraciones_salt_y_hash_truncado(self):
        texto = self._ejecutar("ana")
        _, iteraciones, salt, hash_ = self.usuario.password.split("$")
        self.assertIn("PBKDF2 con SHA-256", texto)
        self.assertIn(iteraciones, texto)
        self.assertIn(salt, texto)
        self.assertIn(hash_[:16] + "…", texto)

    def test_dice_claramente_que_no_hay_texto_plano_y_no_filtra_nada(self):
        texto = self._ejecutar("ana")
        self.assertIn("NO está guardada en texto plano", texto)
        self.assertNotIn(CLAVE, texto)
        self.assertNotIn(self.usuario.password.split("$")[3], texto, "el hash completo no se imprime")

    def test_usuario_inexistente(self):
        with self.assertRaisesMessage(CommandError, "No existe el usuario"):
            self._ejecutar("fantasma")

    def test_usuario_sin_contrasena(self):
        sin_clave = Usuario.objects.create(username="sinclave", rol=Rol.TUTOR)
        sin_clave.set_unusable_password()
        sin_clave.save()
        self.assertIn("no tiene una contraseña", self._ejecutar("sinclave"))
