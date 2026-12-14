# Tarea 1: Despliegue de FuerzaGym en Ubuntu Server

**Estudiante y administrador del sistema:** Juan Alejandro Bravo Peñarreta
**Fecha:** 14/12/2026

## Qué hace mi sistema

FuerzaGym es un sistema para llevar los socios de un gimnasio. Cualquiera puede ver la lista de socios y los planes, pero solo el administrador, después de iniciar sesión, puede registrar, editar o eliminar socios y crear o borrar planes. Cada socio pertenece a un plan (mensual, trimestral, anual), y con la fecha de inicio el sistema calcula cuándo vence y si está al día.

Está hecho con Flask y SQLite. Tiene dos tablas relacionadas, `planes` y `socios`, unidas por `plan_id`. Un plan que todavía tiene socios no se puede borrar, la base no lo deja. La contraseña del administrador no está en el código, se lee de `ADMIN_PASSWORD`, y la base se guarda en la carpeta que diga `DATA_DIR`. La ruta `/api/health` responde `{"ok": true}`.

- [Código del proyecto (.zip)](gimnasio.zip) y [código suelto](gimnasio/app.py)
- [Guía HTML del despliegue con juegos](guia-despliegue-gimnasio.html): hay que descargarla y abrirla en el navegador.

## Cómo lo desplegué

Seguí las etapas del [Tarea1.md](../../Tarea1.md) del profesor, cambiando `miapp` por `gimnasio`:

| Qué | Dónde quedó |
|---|---|
| Código y entorno virtual | `/opt/gimnasio` (dueño `root:gimnasio`) |
| Base de datos | `/var/lib/gimnasio/data.db` (carpeta `700`, dueño `gimnasio`) |
| Copias de seguridad | `/var/backups/gimnasio`, todos los días a las 02:30 con cron |
| Variables y contraseña | `/etc/gimnasio.env` (modo `640`) |
| Servicio | `gimnasio.service`, Gunicorn con 2 workers en `127.0.0.1:8000` |
| Entrada web | nginx en el puerto 80 como proxy inverso |
| Firewall | UFW con solo 22/tcp y 80/tcp |

Los archivos de configuración (`.service`, sitio de nginx y script de respaldo) están en la carpeta `deploy/` del proyecto. También dejé un `desplegar.sh` que hace las etapas en orden, para poder repetir el despliegue si tengo que volver a la instantánea.

Un detalle que aprendí: Flask firma la sesión con una clave secreta, y si cada worker de Gunicorn genera la suya, el inicio de sesión funciona "a veces". Por eso la clave se guarda una sola vez en `/var/lib/gimnasio/secret.key` y todos los workers usan la misma. También agregué `PrivateTmp=true` al servicio, porque con `ProtectSystem=strict` Gunicorn necesita un `/tmp` donde escribir.

## Preguntas

**¿Por qué el usuario `gimnasio` tiene `nologin`?** Porque es una cuenta solo para correr el servicio. Nadie necesita entrar con ella por SSH ni abrir una terminal, así que si alguien consiguiera su contraseña no podría usarla para iniciar sesión.

**¿Qué significa `chmod 700`?** Que el dueño (`gimnasio`) puede leer, escribir y entrar a la carpeta (4+2+1 = 7) y el grupo y los demás no pueden nada (0 y 0). Así la base de datos solo la toca la app.

**¿Qué pasó con el PID al hacer `kill -9`?** PENDIENTE: anotar el PID antes y después. El servicio vuelve solo a los pocos segundos con un PID nuevo, y eso lo explica la línea `Restart=always` (con `RestartSec=3` como espera).

## Evidencias

PENDIENTE: capturas desde la VM.

1. `systemctl status gimnasio` en active (running)
2. `sudo ufw status verbose` con solo 22 y 80
3. `ls -ld /var/lib/gimnasio`
4. `ls -lh /var/backups/gimnasio`
5. El sistema en el navegador con la IP de la VM y la sesión de Juan Bravo
6. Después de `sudo reboot`, `systemctl is-active gimnasio nginx` y los datos siguen ahí

## Retos "rompe y arregla"

PENDIENTE: llenar con lo que se vio en la VM.

| Reto | Qué pasó | Cómo lo arreglé |
|---|---|---|
| Parar el servicio | | |
| Quitar permisos a `/var/lib/gimnasio` | | |
| Error de sintaxis en nginx | | |
| Borrar la regla del puerto 80 | | |

## Lo que me llevo

Lo que más me quedó es que desplegar no es solo "subir el código". Cada pieza tiene una tarea: systemd lo mantiene vivo, nginx recibe las visitas, UFW cierra lo que no se usa, el usuario del servicio limita el daño si algo falla y cron guarda copias. Y cuando algo se rompe, `journalctl` y `nginx -t` casi siempre dicen qué pasó.
