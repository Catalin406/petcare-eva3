# Guía de uso y guion de demostración (EVA 4)

Lenguaje simple, pasos cortos. La idea: **hacer algo en la pantalla y comprobar que quedó guardado en la base de datos (RDS)**.

## Antes de empezar

| Qué | Dónde |
|---|---|
| Frontend (la pantalla) | `http://<IP pública de la EC2 del frontend>/` |
| Para mirar la base de datos | Una terminal SSH en la **EC2 del backend** (RDS es privada y solo se alcanza desde ahí) |

Conéctate a la base con este comando (te pide la clave de RDS):

```bash
psql "host=petcare-db.cp0ekwamk4m9.us-east-1.rds.amazonaws.com port=5432 dbname=petcare_db user=<usuario de RDS> sslmode=require"
```

Dentro de `psql`, `\x` cambia el formato de la tabla y `\q` sale. Deja esta terminal abierta durante la demostración.

### Usuarios de demostración (los crea `python manage.py seed_data`)

| Rol | Usuario | Contraseña | Qué puede hacer en la pantalla |
|---|---|---|---|
| Administrador | `admin` | `Admin#2026Pet` | Todo |
| Recepcionista | `recepcion` | `Recep#2026Pet` | Agregar, editar y eliminar mascotas; pedir y cancelar citas |
| Veterinaria | `dra.munoz` | `Vet#2026Pet` | Solo mirar mascotas y su agenda |
| Veterinario | `dr.fuentes` | `Vet#2026Pet` | Solo mirar mascotas y su agenda |
| Tutora | `carolina.rojas` | `Tutor#2026Pet` | Ver **sus** mascotas; pedir y cancelar **sus** citas |
| Tutor | `felipe.araya` | `Tutor#2026Pet` | Igual, con sus mascotas |
| Tutora | `daniela.soto` | `Tutor#2026Pet` | Igual, con sus mascotas |

---

## Los 10 pasos

### Paso 1 — Iniciar sesión
1. Abre el frontend. Verás la pantalla «PetCare».
2. Escribe usuario `recepcion` y la contraseña. Pulsa **Iniciar sesión**.
3. *Qué decir:* «El sistema me pide usuario y contraseña. Si me equivoco, me avisa con un mensaje claro.» (Prueba una clave mala para mostrarlo.)

### Paso 2 — Conocer el inicio
- Aparecen dos tarjetas grandes, **Mascotas** y **Citas**, y el recuadro «¿Cómo se usa?» con 3 líneas.
- *Qué decir:* «El menú tiene solo tres opciones: Inicio, Mascotas y Citas. Arriba a la derecha está **Cerrar sesión**.»

### Paso 3 — Agregar una mascota con foto
1. Entra a **Mascotas** y pulsa **Agregar mascota**.
2. Elige un dueño (por ejemplo, Carolina Rojas), escribe el nombre `Pelusa`, elige especie, sexo y fecha de nacimiento, y selecciona una **foto**.
3. Pulsa **Guardar**.
4. Aparece el mensaje verde **«Se guardó correctamente»** y `Pelusa` queda en la lista, con su foto.

### Paso 4 — Comprobar en la base de datos (RDS)
En la terminal de `psql`:

```sql
SELECT id, nombre, especie, foto, activa FROM clientes_mascota ORDER BY id DESC LIMIT 3;
```
- Debe aparecer `Pelusa` como la primera fila, con `activa = t` y en la columna `foto` una ruta como `mascotas/....png`.
- *Qué decir:* «Lo que hice en la pantalla ya está en la base de datos de AWS.»

### Paso 5 — Comprobar que la foto está en S3 y es privada
```bash
aws s3 ls s3://petcare-eva4-catalina-2026/mascotas/
```
- Debe aparecer el archivo de la foto.
- Prueba abrir su dirección **sin firma** (`https://petcare-eva4-catalina-2026.s3.amazonaws.com/mascotas/<archivo>`): responde **AccessDenied**, porque el bucket es privado.
- *Qué decir:* «La foto no es pública. La aplicación revisa quién eres y recién ahí entrega un enlace temporal que dura 5 minutos.»

### Paso 6 — Editar la mascota
1. En la tarjeta de `Pelusa` pulsa **Editar**, cambia el nombre a `Pelusa Segunda` y pulsa **Guardar**.
2. Mensaje verde **«Se guardó correctamente»** y la lista se actualiza.
3. Comprueba en `psql`:
```sql
SELECT id, nombre, actualizada_en FROM clientes_mascota ORDER BY id DESC LIMIT 3;
```
   El nombre cambió y `actualizada_en` tiene la hora de ahora.

### Paso 7 — Pedir una cita
1. Cierra sesión (botón **Cerrar sesión**) e inicia sesión como `carolina.rojas`.
2. Entra a **Citas** y pulsa **Pedir cita**.
3. Elige la mascota, el veterinario y una **fecha al menos 2 días en adelante** (el tutor debe pedir con 24 horas de anticipación). Elige una **hora disponible** de la lista y escribe el motivo, por ejemplo `Vacuna anual`.
4. Pulsa **Guardar cita**: aparece **«Se guardó correctamente. Tu cita quedó para el …»** y la cita sale en la lista.

### Paso 8 — Comprobar la cita y cancelarla
1. En `psql`:
```sql
SELECT id, inicio, motivo, estado FROM agenda_cita ORDER BY id DESC LIMIT 3;
```
   La cita nueva aparece con `estado = PROGRAMADA`.
2. En la pantalla, en la cita nueva pulsa **Cancelar cita** y confirma. Mensaje verde de éxito.
3. Repite la consulta de `psql`: ahora el `estado` es `CANCELADA`.
- *Qué decir:* «Nada se borra: la cita queda registrada como cancelada y el horario vuelve a estar libre.»

### Paso 9 — Cada rol ve solo lo suyo
- Como `carolina.rojas`, en **Mascotas** se ven **solo sus 2 mascotas** (Luna y Michi) y **no** hay botones de Agregar, Editar ni Eliminar.
- Cierra sesión e inicia como `dra.munoz`: ve mascotas y su agenda, pero no puede pedir ni cancelar citas.
- *Qué decir:* «El menú cambia según quién eres, y además el servidor revisa el permiso en cada acción, aunque alguien intente saltarse la pantalla.»

### Paso 10 — Seguridad que se puede demostrar
1. **Contraseñas protegidas** (en la EC2 del backend):
```bash
cd ~/petcare-eva3 && source .venv/bin/activate
python manage.py mostrar_hash carolina.rojas
```
   Muestra el algoritmo (PBKDF2 con SHA-256), las iteraciones, el *salt* y el inicio del hash, y la frase **«La contraseña NO está guardada en texto plano»**.
2. **Conexión cifrada a la base:** en `psql` ejecuta
```sql
SELECT ssl, version FROM pg_stat_ssl WHERE pid = pg_backend_pid();
```
   Debe mostrar `ssl = t` y `TLSv1.3`.
3. **Límite de solicitudes (API Gateway):** en una terminal ejecuta
```bash
for i in $(seq 1 15); do curl -s -o /dev/null -w "%{http_code} " https://g2abjxyyz9.execute-api.us-east-1.amazonaws.com/api/mascotas/; done; echo
```
   Verás `401` (sin sesión) y, al superar el límite de 2 por segundo, algunos **`429`** (demasiadas solicitudes). En la pantalla el mensaje es «Estás haciendo demasiadas solicitudes, espera unos segundos.»
4. Pulsa **Cerrar sesión**: vuelves al ingreso y, si intentas abrir `mascotas.html` directamente, te devuelve al ingreso.

---

## Si algo no sale en la demostración

| Qué pasa | Qué hacer |
|---|---|
| «Tu sesión terminó, inicia sesión otra vez.» | La sesión dura 30 minutos: vuelve a iniciar sesión |
| La lista de horas dice «No hay horas libres ese día» | Elige otra fecha (los veterinarios atienden de lunes a viernes) |
| «Como tutor debes pedir la cita con al menos 24 horas de anticipación» | Elige una fecha más lejana, o entra como `recepcion` |
| «No se pudo conectar con el servidor» | Revisa el CORS de la API Gateway y `config.js` (ver `DESPLIEGUE_EVA4.md`) |
| El `seed_data` ya se ejecutó y quieres datos limpios | Puedes ejecutarlo de nuevo: no duplica nada y restablece las claves de demostración |
