# ============================================================
# CORE/TEST_ROLES_FRONTEND.PY / LO QUE EL FRONTEND LE MUESTRA A CADA ROL, YA COMPROBADO EN LA API
# El frontend esconde botones y pantallas según el rol, pero quien manda es el servidor.
# Estas pruebas cuidan las reglas clave: recepción ve las horas libres pero NO edita horarios,
# solo el administrador elimina citas, el tutor ve solo lo suyo y el veterinario solo su agenda.
# ============================================================
import json
from datetime import timedelta

from django.test import TestCase

from agenda.models import Cita, DisponibilidadSemanal
from usuarios.models import Rol

from .fabricas import CLAVE, crear_mascota, crear_profesional, crear_tutor, crear_usuario, fecha_futura, momento


class RolesFrontendApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = crear_usuario("admin", Rol.ADMINISTRADOR)
        cls.recepcion = crear_usuario("recep", Rol.RECEPCIONISTA)
        cls.prof1 = crear_profesional("vet1")
        cls.prof2 = crear_profesional("vet2")
        cls.tutor1 = crear_tutor("ana", "12345678")
        cls.tutor2 = crear_tutor("beto", "87654321")
        cls.mascota1 = crear_mascota(cls.tutor1, "Firulais")
        cls.mascota2 = crear_mascota(cls.tutor2, "Michi")
        inicio = momento(fecha_futura(10), "10:00")
        cls.cita1 = Cita.objects.create(mascota=cls.mascota1, profesional=cls.prof1, inicio=inicio, fin=inicio + timedelta(minutes=30), motivo="Control")
        cls.cita2 = Cita.objects.create(mascota=cls.mascota2, profesional=cls.prof2, inicio=inicio, fin=inicio + timedelta(minutes=30), motivo="Vacuna")

    def _cabecera(self, usuario):
        r = self.client.post("/api/auth/token/", {"username": usuario.username, "password": CLAVE}, content_type="application/json")
        return {"HTTP_AUTHORIZATION": f"Bearer {r.json()['access']}"}

    def _llamar(self, usuario, metodo, ruta, cuerpo=None):
        extra = self._cabecera(usuario)
        if metodo == "get":
            return self.client.get(ruta, **extra)
        return getattr(self.client, metodo)(ruta, json.dumps(cuerpo or {}), content_type="application/json", **extra)

    # ---------- horarios: recepción solo mira, el administrador edita ----------
    def test_recepcion_ve_las_horas_libres_de_cada_veterinario(self):
        r = self._llamar(self.recepcion, "get", f"/api/profesionales/{self.prof1.pk}/horarios/?fecha={fecha_futura(12).isoformat()}")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(b["estado"] == "LIBRE" for b in r.json()))

    def test_recepcion_no_puede_editar_horarios_pero_el_administrador_si(self):
        franja = DisponibilidadSemanal.objects.filter(profesional=self.prof1).first()
        nueva = {"profesional": self.prof1.pk, "dia_semana": 0, "hora_inicio": "19:00", "hora_fin": "20:00", "duracion_bloque_min": 30}
        for metodo, ruta, cuerpo in (
            ("post", "/api/disponibilidades/", nueva),
            ("patch", f"/api/disponibilidades/{franja.pk}/", {"hora_fin": "17:00"}),
            ("delete", f"/api/disponibilidades/{franja.pk}/", None),
            ("post", "/api/bloqueos/", {}),
        ):
            with self.subTest(metodo=metodo, ruta=ruta):
                self.assertEqual(self._llamar(self.recepcion, metodo, ruta, cuerpo).status_code, 403)
        self.assertTrue(DisponibilidadSemanal.objects.filter(pk=franja.pk).exists())
        self.assertEqual(self._llamar(self.admin, "post", "/api/disponibilidades/", nueva).status_code, 201)
        self.assertEqual(self._llamar(self.admin, "delete", f"/api/disponibilidades/{franja.pk}/").status_code, 204)

    def test_el_tutor_no_ve_ni_edita_horarios(self):
        self.assertEqual(self._llamar(self.tutor1.usuario, "get", "/api/disponibilidades/").status_code, 403)
        self.assertEqual(self._llamar(self.tutor1.usuario, "post", "/api/disponibilidades/", {}).status_code, 403)

    # ---------- citas: solo el administrador elimina ----------
    def test_solo_el_administrador_elimina_citas(self):
        for usuario in (self.recepcion, self.tutor1.usuario, self.prof1.usuario):
            with self.subTest(usuario=usuario.username):
                self.assertEqual(self._llamar(usuario, "delete", f"/api/citas/{self.cita1.pk}/").status_code, 403)
        self.assertTrue(Cita.objects.filter(pk=self.cita1.pk).exists())
        self.assertEqual(self._llamar(self.admin, "delete", f"/api/citas/{self.cita1.pk}/").status_code, 204)
        self.assertFalse(Cita.objects.filter(pk=self.cita1.pk).exists())

    def test_el_veterinario_no_crea_citas(self):
        self.assertEqual(self._llamar(self.prof1.usuario, "post", "/api/citas/", {}).status_code, 403)

    # ---------- cada rol ve solo lo suyo ----------
    def test_el_tutor_ve_solo_sus_mascotas_y_citas(self):
        mascotas = self._llamar(self.tutor1.usuario, "get", "/api/mascotas/").json()["results"]
        self.assertEqual([m["nombre"] for m in mascotas], ["Firulais"])
        citas = self._llamar(self.tutor1.usuario, "get", "/api/citas/").json()["results"]
        self.assertEqual([c["id"] for c in citas], [self.cita1.pk])
        self.assertEqual(self._llamar(self.tutor1.usuario, "get", f"/api/citas/{self.cita2.pk}/").status_code, 404)

    def test_el_tutor_no_ve_los_tutores_de_otros(self):
        tutores = self._llamar(self.tutor1.usuario, "get", "/api/tutores/").json()["results"]
        self.assertEqual(len(tutores), 1)

    def test_el_veterinario_ve_solo_su_agenda(self):
        citas = self._llamar(self.prof1.usuario, "get", "/api/citas/").json()["results"]
        self.assertEqual([c["id"] for c in citas], [self.cita1.pk])
        self.assertEqual(self._llamar(self.prof1.usuario, "get", f"/api/citas/{self.cita2.pk}/").status_code, 404)

    def test_el_veterinario_no_crea_ni_edita_mascotas_ni_tutores(self):
        self.assertEqual(self._llamar(self.prof1.usuario, "post", "/api/mascotas/", {}).status_code, 403)
        self.assertEqual(self._llamar(self.prof1.usuario, "post", "/api/tutores/", {}).status_code, 403)
        self.assertEqual(self._llamar(self.prof1.usuario, "get", "/api/tutores/").status_code, 403)

    def test_recepcion_y_administrador_ven_todas_las_citas(self):
        for usuario in (self.admin, self.recepcion):
            ids = {c["id"] for c in self._llamar(usuario, "get", "/api/citas/").json()["results"]}
            self.assertEqual(ids, {self.cita1.pk, self.cita2.pk})
