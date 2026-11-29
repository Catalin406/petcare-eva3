# ============================================================
# CORE/ARCHIVOS.PY / ARCHIVOS PRIVADOS (FOTOS Y EXÁMENES)
# Estos archivos son datos clínicos: nunca son públicos. Solo se entregan
# con una vista que verifica login y permisos (entregar_archivo).
# Dónde se guardan depende de USAR_S3:
#   False -> en disco, carpeta archivos_privados/ (desarrollo y pruebas).
#            Nginx NUNCA debe exponer esa carpeta.
#   True  -> en un bucket PRIVADO de Amazon S3. La vista revisa permisos y recién
#            ahí responde con una dirección prefirmada que vence en 5 minutos.
# ============================================================
import mimetypes
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.http import FileResponse, Http404, HttpResponseRedirect


class AlmacenamientoPrivado(FileSystemStorage):
    """
    Guarda en ARCHIVOS_PRIVADOS_ROOT, leído de settings en CADA uso (no al importar),
    para que las pruebas puedan apuntar a una carpeta temporal.
    Pedir .url falla a propósito: estos archivos NO tienen ruta pública.
    """

    def url(self, name):
        raise ValueError("Los archivos privados no tienen URL pública: se entregan con una vista protegida.")

    @property
    def base_location(self):
        return settings.ARCHIVOS_PRIVADOS_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)


def almacenamiento_s3():
    """
    Almacenamiento en un bucket PRIVADO de S3. Cada opción está escrita a propósito:
      - sin ACL públicas (default_acl=None)
      - direcciones prefirmadas (querystring_auth) que vencen a los 5 minutos
      - firma s3v4 y un nombre nuevo si el archivo ya existe (no pisa nada)
    No se pasan claves de acceso: boto3 usa solo el rol de IAM de la EC2.
    """
    from storages.backends.s3 import S3Storage

    return S3Storage(
        bucket_name=settings.AWS_STORAGE_BUCKET_NAME,
        region_name=settings.AWS_S3_REGION_NAME,
        default_acl=None,
        querystring_auth=settings.AWS_QUERYSTRING_AUTH,
        querystring_expire=settings.AWS_QUERYSTRING_EXPIRE,
        signature_version=settings.AWS_S3_SIGNATURE_VERSION,
        file_overwrite=settings.AWS_S3_FILE_OVERWRITE,
    )


def almacenamiento_privado():
    # Función (no instancia) para que las migraciones no guarden rutas absolutas de esta máquina.
    # Se evalúa una vez al arrancar: cambiar USAR_S3 requiere reiniciar Gunicorn.
    if settings.USAR_S3:
        return almacenamiento_s3()
    return AlmacenamientoPrivado()


def direccion_del_archivo(campo_archivo, direccion_protegida):
    """
    Dirección que la API entrega al cliente para ver un archivo (solo a quien ya puede ver el objeto).
    Con S3: la dirección prefirmada de 5 minutos (sirve en una etiqueta <img>, sin cabeceras).
    En disco: la dirección de la acción protegida de la API (pide el token JWT).
    `direccion_protegida` es una función para no calcularla si no hace falta.
    """
    if not campo_archivo:
        return None
    if settings.USAR_S3:
        return campo_archivo.url
    return direccion_protegida()


def _redirigir_a_s3(campo_archivo, descargar):
    """Quien llama ya verificó login y permisos. Responde con la dirección prefirmada (5 min)."""
    parametros = None
    if descargar:
        nombre = os.path.basename(campo_archivo.name).replace('"', "")
        parametros = {"ResponseContentDisposition": f'attachment; filename="{nombre}"'}
    direccion = campo_archivo.storage.url(campo_archivo.name, parameters=parametros)
    respuesta = HttpResponseRedirect(direccion)
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


def entregar_archivo(campo_archivo, descargar=False):
    """Responde con el archivo (o redirige a S3); 404 si no existe. Quien llama ya verificó permisos."""
    if not campo_archivo:
        raise Http404("El registro no tiene archivo.")
    if settings.USAR_S3:
        return _redirigir_a_s3(campo_archivo, descargar)
    try:
        abierto = campo_archivo.open("rb")
    except FileNotFoundError:
        raise Http404("El archivo ya no está disponible.")
    tipo, _ = mimetypes.guess_type(campo_archivo.name)
    respuesta = FileResponse(
        abierto,
        content_type=tipo or "application/octet-stream",
        as_attachment=descargar,
        filename=os.path.basename(campo_archivo.name),
    )
    # Datos clínicos: que ningún proxy o navegador compartido los guarde.
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta
