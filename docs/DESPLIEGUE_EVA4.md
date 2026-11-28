# Despliegue de la EVA 4 — pasos exactos y cortos

Cómo queda el sistema:

```
Navegador ──▶ EC2 del FRONTEND (Nginx, archivos estáticos)
    │
    └─ JSON + JWT ─▶ API Gateway (límite 2 solicitudes/seg) ─▶ EC2 del BACKEND (Nginx → Gunicorn → Django)
                                                                   ├──▶ RDS PostgreSQL 16 (base, TLS)
                                                                   └──▶ S3 privado (fotos y exámenes, rol de IAM)
                     CloudWatch: métricas, logs y alarmas de todo lo anterior
```

Datos que ya tienes (no son secretos):

| Pieza | Valor |
|---|---|
| Backend (sitio actual) | `https://codelab-catalina.duckdns.org` |
| API Gateway | `https://g2abjxyyz9.execute-api.us-east-1.amazonaws.com` (etapa `$default`) |
| RDS | `petcare-db.cp0ekwamk4m9.us-east-1.rds.amazonaws.com` · puerto 5432 · base `petcare_db` |
| Bucket S3 | `petcare-eva4-catalina-2026` · región `us-east-1` |

---

## A. Actualizar la EC2 del BACKEND

Conéctate por SSH a la EC2 del backend y ejecuta, en este orden.

### A.1 Antes de empezar (en la consola de AWS, una sola vez)
- **RDS**: el grupo de seguridad de la base debe permitir el puerto **5432** *solo desde el grupo de seguridad de la EC2 del backend*.
- **IAM**: el rol de la EC2 (`LabInstanceProfile`) debe poder usar el bucket: `s3:PutObject`, `s3:GetObject` y `s3:ListBucket` sobre `petcare-eva4-catalina-2026`.
- **API Gateway**: la ruta `ANY /api/{proxy+}` apunta a `https://codelab-catalina.duckdns.org/api/{proxy}`.

### A.2 Código nuevo
```bash
cd ~/petcare-eva3
git fetch origin
git checkout eva4          # (o la rama en la que dejes la EVA 4)
git pull
source .venv/bin/activate
pip install -r requirements.txt
```

### A.3 Variables de entorno (`.env`)
```bash
nano .env
```
Usa [`deploy/env.produccion.ejemplo`](../deploy/env.produccion.ejemplo) como guía. Lo nuevo de la EVA 4:

```
DB_HOST=petcare-db.cp0ekwamk4m9.us-east-1.rds.amazonaws.com
DB_PORT=5432
DB_NAME=petcare_db
DB_USER=<usuario de RDS>
DB_PASSWORD=<clave de RDS>
DB_SSLMODE=require
USAR_S3=True
AWS_STORAGE_BUCKET_NAME=petcare-eva4-catalina-2026
AWS_S3_REGION_NAME=us-east-1
```
- **No** pongas claves de AWS: la EC2 usa su rol.
- **No** definas `CORS_ALLOWED_ORIGINS` en el servidor (CORS lo maneja la API Gateway).
- Ninguna variable puede quedar vacía (`VAR=`): bórrala si no la usas.

### A.4 Comprobar la conexión cifrada a RDS
```bash
python manage.py shell -c "from django.db import connection as c; k=c.cursor(); k.execute('select ssl, version from pg_stat_ssl where pid = pg_backend_pid()'); print(k.fetchone())"
```
Debe imprimir `(True, 'TLSv1.3')` (o `TLSv1.2`). Si imprime `False`, revisa `DB_SSLMODE=require`.

### A.5 Migrar y cargar datos
```bash
python manage.py migrate
python manage.py seed_data
python manage.py collectstatic --noinput
python manage.py check --deploy
```
- `migrate` crea las tablas en RDS y activa la extensión `btree_gist`. Si falla con *permission denied to create extension*, entra a RDS con el usuario administrador y ejecuta `CREATE EXTENSION IF NOT EXISTS btree_gist;` dentro de `petcare_db`.
- `seed_data` imprime al final los **usuarios de demostración**. Sube también los PDF de los exámenes de ejemplo al bucket (por eso el rol de IAM necesita `PutObject`).
- `check --deploy` debe terminar sin advertencias.

### A.6 Reiniciar y probar
```bash
sudo systemctl restart gunicorn-petcare
sudo systemctl status gunicorn-petcare --no-pager      # debe decir "active (running)"
```
Pruebas rápidas (desde cualquier lugar):
```bash
# Directo al backend: sin token debe responder 401 (la API exige iniciar sesión)
curl -s -o /dev/null -w "backend: %{http_code}\n" https://codelab-catalina.duckdns.org/api/mascotas/

# Por la API Gateway: lo mismo
curl -s -o /dev/null -w "gateway: %{http_code}\n" https://g2abjxyyz9.execute-api.us-east-1.amazonaws.com/api/mascotas/

# Iniciar sesión por la API Gateway: debe devolver "access" y "refresh"
curl -s -X POST https://g2abjxyyz9.execute-api.us-east-1.amazonaws.com/api/auth/token/ \
     -H "Content-Type: application/json" -d '{"username":"recepcion","password":"<clave de recepcion del seed_data>"}'
```
El backend **no cambia de configuración de Nginx**: [`deploy/nginx-petcare.conf`](../deploy/nginx-petcare.conf) sigue igual. La API Gateway se conecta al mismo dominio con HTTPS y Nginx ya reenvía `X-Forwarded-Proto`; los bloques que niegan `/media/` y `/archivos_privados/` siguen siendo útiles.

---

## B. Montar el FRONTEND en la EC2 nueva

### B.1 Crear la EC2 (consola de AWS)
- Ubuntu 24.04, tamaño pequeño (`t3.micro` o similar).
- Grupo de seguridad: **22** solo desde tu IP, **80** desde cualquier lugar. No abras nada más.

### B.2 Instalar Nginx y copiar el frontend
```bash
sudo apt update && sudo apt install -y nginx git
cd ~ && git clone https://github.com/Catalin406/petcare-eva3.git
cd petcare-eva3 && git checkout eva4

sudo mkdir -p /var/www/petcare-frontend
sudo cp -r frontend/* /var/www/petcare-frontend/
```
Si cambió la dirección de la API Gateway, edita **un solo archivo**: `sudo nano /var/www/petcare-frontend/config.js`.

### B.3 Configurar Nginx
```bash
sudo cp deploy/nginx-frontend.conf /etc/nginx/sites-available/petcare-frontend
sudo ln -s /etc/nginx/sites-available/petcare-frontend /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t                    # debe decir "syntax is ok"
sudo systemctl reload nginx
```

### B.4 Permitir al frontend en la API Gateway (CORS)
En la consola de AWS → **API Gateway** → tu API → **CORS** → configurar:

| Campo | Valor |
|---|---|
| Access-Control-Allow-Origin | `http://<IP pública de la EC2 del frontend>` (sin barra final) |
| Access-Control-Allow-Methods | `GET, POST, PATCH, DELETE, OPTIONS` |
| Access-Control-Allow-Headers | `authorization, content-type` |
| Access-Control-Max-Age | `300` |

Sin esto el navegador bloquea las llamadas (verás «No se pudo conectar con el servidor»).

### B.5 Probar
Abre `http://<IP pública de la EC2 del frontend>/` → inicia sesión con un usuario de demostración. Guía completa en [`GUIA_DE_USO.md`](GUIA_DE_USO.md).

Para actualizar el frontend después de un cambio:
```bash
cd ~/petcare-eva3 && git pull && sudo cp -r frontend/* /var/www/petcare-frontend/
```

> **HTTPS (recomendado):** el frontend en `http://` funciona para la demostración, pero la página podría ser alterada en el camino. Para cerrarlo, asocia un nombre (por ejemplo otro subdominio de DuckDNS) a la EC2 del frontend y usa `sudo certbot --nginx -d <tu-subdominio>`; luego actualiza el origen en el CORS de la API Gateway.

---

## C. Qué mirar en CloudWatch (sin instalar nada extra)

| Qué | Dónde | Para qué sirve |
|---|---|---|
| **API Gateway** → `Count`, `4XXError`, `5XXError`, `Latency` | CloudWatch → Métricas → ApiGateway | Ver el tráfico, los rechazos 401/403/**429** (límite de 2 por segundo) y los errores del servidor |
| **RDS** → `CPUUtilization`, `DatabaseConnections`, `FreeStorageSpace` | CloudWatch → Métricas → RDS | Comprobar que la base está sana |
| **EC2** → `CPUUtilization`, `StatusCheckFailed` | CloudWatch → Métricas → EC2 | Detectar servidores caídos o saturados |
| **Alarma sugerida** | CloudWatch → Alarmas | `5XXError` mayor que 0 durante 5 minutos |
| **Registros de la aplicación** | En la EC2: `sudo journalctl -u gunicorn-petcare -n 50` y `/var/log/nginx/access.log` | Ver qué pasó en una petición concreta (para enviarlos a CloudWatch Logs hay que instalar el *CloudWatch Agent*; es opcional) |

---

## D. Si algo falla

| Síntoma | Qué revisar |
|---|---|
| `could not connect to server` al migrar | Grupo de seguridad de RDS (5432 desde la EC2 del backend) y `DB_HOST` |
| `FATAL: no pg_hba.conf entry … no encryption` | Falta `DB_SSLMODE=require` (RDS exige TLS) |
| `permission denied to create extension "btree_gist"` | Crear la extensión con el usuario administrador de RDS (paso A.5) |
| `USAR_S3=True necesita AWS_STORAGE_BUCKET_NAME` | Falta (o está vacío) el nombre del bucket en `.env` |
| `AccessDenied` / `Unable to locate credentials` al subir una foto | El rol de IAM de la EC2 no tiene permisos sobre el bucket |
| La foto no se ve, pero el resto sí | La dirección prefirmada dura 5 minutos: recarga la página. Revisa también la sección `img-src` de la cabecera CSP de `nginx-frontend.conf` |
| «No se pudo conectar con el servidor» en el frontend | CORS de la API Gateway (paso B.4) o `API_BASE` mal escrito en `config.js` |
| Error **429** en el frontend | Superaste 2 solicitudes por segundo: espera unos segundos |
| 502 Bad Gateway | `sudo systemctl status gunicorn-petcare` y `journalctl -u gunicorn-petcare -n 50` |
| 400 Bad Request al entrar por la API Gateway | Falta el dominio en `ALLOWED_HOSTS` |
