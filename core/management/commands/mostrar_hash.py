# ============================================================
# COMANDO mostrar_hash
#   python manage.py mostrar_hash <usuario>
# Sirve para DEMOSTRAR que las contraseñas no se guardan en texto plano:
# muestra, en palabras simples, el algoritmo, las iteraciones, el salt y
# el comienzo del hash que hay en la base de datos para ese usuario.
# ============================================================
from django.core.management.base import BaseCommand, CommandError

from usuarios.models import Usuario

# Nombres en lenguaje simple para los algoritmos que usa Django
NOMBRES = {
    "pbkdf2_sha256": "PBKDF2 con SHA-256",
    "pbkdf2_sha1": "PBKDF2 con SHA-1 (antiguo)",
    "md5": "MD5 (solo se usa en las pruebas automáticas)",
}


class Command(BaseCommand):
    help = "Muestra cómo se guarda (hasheada) la contraseña de un usuario. Nunca muestra la contraseña real."

    def add_arguments(self, parser):
        parser.add_argument("usuario", help="Nombre de usuario, por ejemplo: admin")

    def handle(self, *args, **opciones):
        nombre = opciones["usuario"]
        try:
            usuario = Usuario.objects.get(username=nombre)
        except Usuario.DoesNotExist:
            raise CommandError(f"No existe el usuario «{nombre}».")

        guardado = usuario.password
        escribir = self.stdout.write
        escribir(self.style.MIGRATE_HEADING(f"\nContraseña del usuario «{usuario.username}» en la base de datos"))

        if not usuario.has_usable_password():
            escribir("Este usuario no tiene una contraseña asignada (no puede iniciar sesión con clave).")
            return

        # Formato de Django:  algoritmo$iteraciones$salt$hash   (MD5 no tiene iteraciones)
        partes = guardado.split("$")
        if len(partes) == 4:
            algoritmo, iteraciones, salt, hash_ = partes
        elif len(partes) == 3:
            algoritmo, salt, hash_ = partes
            iteraciones = "no aplica"
        else:
            raise CommandError("La contraseña tiene un formato que este comando no reconoce.")

        escribir(f"  Algoritmo     : {NOMBRES.get(algoritmo, algoritmo)}")
        escribir(f"  Iteraciones   : {iteraciones}  (cuántas veces se repite el cálculo; más veces = más difícil de atacar)")
        escribir(f"  Salt          : {salt}  (texto aleatorio propio de este usuario)")
        escribir(f"  Hash (inicio) : {hash_[:16]}…  (solo se muestra el comienzo)")
        escribir("")
        escribir(self.style.SUCCESS("La contraseña NO está guardada en texto plano."))
        escribir("Del hash no se puede volver a la contraseña. Para validar un ingreso, Django repite el cálculo")
        escribir("con la clave escrita y el mismo salt, y compara los resultados.")
        escribir("")
