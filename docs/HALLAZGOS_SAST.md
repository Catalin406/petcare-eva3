# Hallazgos de seguridad estática (SAST) — PetCare EVA 4

SAST significa *análisis estático de seguridad*: una herramienta lee el código **sin ejecutarlo** y avisa de prácticas peligrosas. Aquí se usaron dos revisiones automáticas: `check --deploy` de Django y `bandit`. El análisis de **SonarQube** se ejecuta aparte (ver el final de este documento).

## 1. Cómo se ejecutó

```bash
# Revisión de configuración de Django para producción (con las variables del servidor simuladas)
DEBUG=False DETRAS_DE_PROXY_HTTPS=True DB_SSLMODE=require USAR_S3=True \
AWS_STORAGE_BUCKET_NAME=petcare-eva4-catalina-2026 \
ALLOWED_HOSTS=codelab-catalina.duckdns.org,localhost,127.0.0.1 \
CSRF_TRUSTED_ORIGINS=https://codelab-catalina.duckdns.org \
SECRET_KEY=<una clave larga y aleatoria> \
python manage.py check --deploy --fail-level WARNING

# Revisión del código Python con bandit (se instala solo para esto; NO está en requirements.txt)
pip install bandit
bandit -r . -x ./venv,./.venv,./tests
```

## 2. Resultado

### `python manage.py check --deploy`
**Sin advertencias** (`System check identified no issues (1 silenced)`). La única regla silenciada a propósito es `security.W021` (HSTS *preload*): el *preload* es casi irreversible en los navegadores y no corresponde a un sitio de evaluación. Está comentado en `config/settings.py`.

Lo que sí se cumple (y `check --deploy` lo verifica): cookies de sesión y CSRF seguras, redirección a HTTPS, HSTS activo, `DEBUG=False`, `SECRET_KEY` larga y `ALLOWED_HOSTS` definido.

### `bandit -r . -x ./venv,./.venv,./tests`
Se analizaron 8.024 líneas. **0 hallazgos de severidad ALTA, 0 MEDIA y 19 BAJA.**

| Regla | Qué detecta | Cantidad | Dónde | Decisión |
|---|---|---|---|---|
| B105 | "Posible contraseña escrita en el código" | 2 | `clientes/serializers.py:52`, `config/settings.py:294` | **No se corrige: falso positivo** (ver 3.1) |
| B105 / B106 | Contraseñas de ejemplo en pruebas | 8 | `*/tests.py`, `core/test_*.py` | **No se corrige** (ver 3.2) |
| B404 / B603 | Uso del módulo `subprocess` | 9 | `core/test_*.py` | **No se corrige** (ver 3.3) |

El código de la aplicación (no de pruebas) solo tiene los 2 falsos positivos. Para verlo sin ruido:

```bash
bandit -r . -x "./venv,./.venv,./tests,./staticfiles,./*/tests.py,./core/test_*.py"
```

## 3. Justificación de lo que NO se corrigió

### 3.1 Falsos positivos en el código de la aplicación (2)
- **`clientes/serializers.py:52`** — `{"password": "La contraseña inicial es obligatoria al crear."}`. Es el **mensaje de error** que se devuelve al usuario; la palabra `password` es el nombre del campo. No hay ninguna contraseña real.
- **`config/settings.py:294`** — `"TOKEN_OBTAIN_SERIALIZER": "usuarios.tokens.TokenConRolSerializer"`. Es la **ruta de una clase de Python**; bandit se confunde porque la clave contiene la palabra `TOKEN`.

No se agregó `# nosec` para no ocultar la regla: así la próxima persona que lea el informe ve el motivo aquí.

### 3.2 Contraseñas de ejemplo (B105 y B106)
Aparecen **solo en archivos de pruebas** (`tests.py`, `test_*.py`) y en la fábrica de datos de prueba. Son claves de mentira que se usan en una base de datos temporal que se destruye al terminar. Ninguna es una credencial real.

Las contraseñas de **demostración** (`seed_data`) son públicas a propósito (están en el README y en la guía de uso) y solo existen en el entorno de evaluación; no dan acceso a nada fuera de él. En el servidor real deben usarse claves propias.

### 3.3 Uso de `subprocess` en pruebas (B404 y B603)
Las pruebas ejecutan `python manage.py check --deploy` y leen la configuración **en un proceso nuevo**, para comprobar cómo arrancaría el servidor con otras variables de entorno. Los comandos son **fijos** (no incluyen texto que escriba un usuario) y se ejecutan solo al correr las pruebas, nunca dentro de la aplicación.

## 4. Otras revisiones de seguridad hechas a mano en esta etapa

| Revisión | Resultado |
|---|---|
| Claves de AWS en el código o en `.env` | No existen. La EC2 usa el rol de IAM (`LabInstanceProfile`). Una prueba busca el prefijo `AKIA` y las variables `AWS_*_KEY`. |
| Archivos clínicos (fotos y exámenes) | Bucket privado; la vista revisa login y permisos y recién después entrega una dirección prefirmada de 5 minutos. Pruebas para tutor ajeno (404), recepción (403) y anónimo (login). |
| Contraseñas de usuarios | PBKDF2 con SHA-256 (1.000.000 de iteraciones y *salt* propio). MD5 solo existe dentro del bloque de pruebas. El comando `mostrar_hash` lo demuestra. |
| Conexión a la base de datos | `DB_SSLMODE=require` cifra la conexión con RDS (TLS). |
| CORS | Apagado en producción (lo maneja la API Gateway). Solo se activa con `CORS_ALLOWED_ORIGINS`. |
| Frontend | Sin librerías externas; nunca arma HTML con datos de la base (sin `innerHTML`), así que un nombre malicioso no puede ejecutar código; el token vive en `sessionStorage` (se borra al cerrar la pestaña). Una prueba lo vigila. |
| Dependencias | Versiones fijas en `requirements.txt`. Para revisarlas: `pip install pip-audit` y `pip-audit -r requirements.txt` (no se ejecutó en esta etapa). |

## 5. SonarQube

La configuración está en `sonar-project.properties` (excluye migraciones, `.venv`, `staticfiles` y los archivos privados). Se ejecuta con el servidor de SonarQube que tengas:

```bash
sonar-scanner -Dsonar.host.url=http://<tu-servidor-sonar>:9000 -Dsonar.token=<tu-token>
```

El token **nunca** se escribe en el repositorio: se pasa por la línea de comandos o por una variable de entorno.

Qué esperar en el primer informe (para poder explicarlo):
- Avisos de "credenciales escritas en el código" en las pruebas y en los datos de demostración → ver 3.2.
- Avisos de duplicación o de funciones largas en las plantillas y las pruebas → no afectan la seguridad.
- Cualquier hallazgo **nuevo** que no esté en este documento debe revisarse y corregirse o justificarse aquí.
