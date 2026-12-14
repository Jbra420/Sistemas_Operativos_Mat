# Tarea 1: Despliegue de FuerzaGym en Ubuntu Server

**Estudiante y administrador del sistema:** Juan Alejandro Bravo Peñarreta
**Fecha:** 14/12/2026
**Ubuntu:** 26.04.1 LTS (VM en UTM)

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

La VM es Ubuntu Server 26.04.1 LTS en UTM (Mac). Antes de empezar le tomé una instantánea y cambié la red de NAT a puente, con lo que quedó en `192.168.20.167`. Tuve tres tropiezos:

- La VM no traía `unzip`, así que descomprimí el zip con `python3 -m zipfile -e`.
- Gunicorn 27 se quejaba en el log de `Read-only file system: '/opt/gimnasio/.gunicorn'`, porque con `ProtectSystem=strict` no puede crear su socket de control. Lo resolví agregando `--no-control-socket` al `ExecStart`.
- En el Wi-Fi la red en puente se caía a ratos y en un reinicio la VM recibió otra IP. Las capturas son en puente, pero para presentar dejé la red de UTM en modo compartido, donde el sistema abre en `http://192.168.64.4`.

Un detalle que aprendí: Flask firma la sesión con una clave secreta, y si cada worker de Gunicorn genera la suya, el inicio de sesión funciona "a veces". Por eso la clave se guarda una sola vez en `/var/lib/gimnasio/secret.key` y todos los workers usan la misma. También agregué `PrivateTmp=true` al servicio, porque con `ProtectSystem=strict` Gunicorn necesita un `/tmp` donde escribir.

## Preguntas

**¿Por qué el usuario `gimnasio` tiene `nologin`?** Porque es una cuenta solo para correr el servicio. Nadie necesita entrar con ella por SSH ni abrir una terminal, así que si alguien consiguiera su contraseña no podría usarla para iniciar sesión.

**¿Qué significa `chmod 700`?** Que el dueño (`gimnasio`) puede leer, escribir y entrar a la carpeta (4+2+1 = 7) y el grupo y los demás no pueden nada (0 y 0). Así la base de datos solo la toca la app.

**¿Qué pasó con el PID al hacer `kill -9`?** El proceso principal de Gunicorn tenía el PID 910. Lo maté con `kill -9`, y a los 4 segundos systemd ya lo había levantado otra vez con el PID 1522 y sus dos workers. Eso lo explica la línea `Restart=always`, con `RestartSec=3` como espera.

![kill del PID](imagenes10/06-kill-pid.png)

## Evidencias

**1. Servicio activo**

![systemctl status](imagenes10/01-servicio.png)

**2. Firewall con solo 22 y 80**

![ufw status](imagenes10/02-firewall.png)

**3. Dueño y permisos de la carpeta de datos**

![ls -ld](imagenes10/03-permisos.png)

**4. Copias de seguridad y tarea de cron**

![backups](imagenes10/04-respaldo.png)

**5. El sistema en el navegador con la IP de la VM y la sesión de Juan Bravo.** Antes registré 5 socios, edité a Lucía Ortega (le cambié el plan y el teléfono) y eliminé a Pedro Sánchez.

![navegador](imagenes10/05-navegador.png)

**6. Prueba final.** Después de `sudo reboot`, los dos servicios arrancaron solos, `/api/health` respondió `{"ok":true}` y los 4 socios seguían ahí.

![después del reboot](imagenes10/07-reboot.png)

![socios después del reboot](imagenes10/08-reboot-navegador.png)

## Retos "rompe y arregla"

| Reto | Qué pasó | Cómo lo arreglé |
|---|---|---|
| `systemctl stop gimnasio` | Desde el Mac, `502 Bad Gateway`. nginx seguía vivo, pero en su `error.log` decía `connect() failed (111: Connection refused)` hacia `127.0.0.1:8000`, es decir, no había nadie detrás. | `systemctl start gimnasio` y volvió el 200. |
| `chmod 000 /var/lib/gimnasio` | Al reiniciar el servicio, otra vez 502. En `journalctl` salía `PermissionError: [Errno 13] Permission denied: '/var/lib/gimnasio/secret.key'` y luego `Failed with result 'exit-code'`. | `chown gimnasio:gimnasio`, `chmod 700` y restart. |
| Quitar el `;` de `listen 80` | `nginx -t` dio `invalid parameter "server_name" in /etc/nginx/sites-enabled/gimnasio:3` y `test failed`. Como no recargué, la web siguió funcionando con la config anterior. | Corregí la línea y `nginx -t` dijo `test is successful`. |
| `ufw delete allow 80/tcp` | El `curl` desde el Mac no recibió nada y se cortó por tiempo (código 28). No es un error, es silencio: el firewall descarta los paquetes. | `ufw allow 80/tcp` y volvió el 200. |

![reto 1](imagenes10/09-reto1-stop.png)
![reto 2](imagenes10/10-reto2-permisos.png)
![reto 3](imagenes10/11-reto3-nginx.png)
![reto 4](imagenes10/12-reto4-ufw.png)

Lo que más me sirvió de los retos fue aprender a diferenciar los síntomas: un 502 significa que nginx está bien y la app no, mientras que un timeout apunta al firewall.

## Lo que me llevo

Lo que más me quedó es que desplegar no es solo "subir el código". Cada pieza tiene una tarea: systemd lo mantiene vivo, nginx recibe las visitas, UFW cierra lo que no se usa, el usuario del servicio limita el daño si algo falla y cron guarda copias. Y cuando algo se rompe, `journalctl` y `nginx -t` casi siempre dicen qué pasó.
