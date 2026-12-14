#!/bin/bash
# Despliegue de FuerzaGym en Ubuntu Server (etapas 1, 2, 4, 5, 6, 7 y 9 de Tarea1.md).
# Uso, desde la carpeta descomprimida:  sudo bash desplegar.sh
set -e
APP=gimnasio
ORIGEN="$(cd "$(dirname "$0")" && pwd)"
[ "$EUID" -eq 0 ] || { echo "Ejecuta con sudo: sudo bash desplegar.sh"; exit 1; }

echo "== Etapa 1: programas"
apt update
apt install -y python3 python3-venv nginx sqlite3 ufw curl unzip

echo "== Etapa 2: usuario, carpetas y permisos"
id "$APP" &>/dev/null || useradd --system --home-dir /opt/$APP --shell /usr/sbin/nologin $APP
mkdir -p /opt/$APP /var/lib/$APP /var/backups/$APP
chown -R $APP:$APP /var/lib/$APP /var/backups/$APP
chmod 700 /var/lib/$APP

echo "== Etapas 3 y 4: código y entorno virtual"
cp -r "$ORIGEN"/app.py "$ORIGEN"/requirements.txt "$ORIGEN"/templates "$ORIGEN"/static /opt/$APP/
python3 -m venv /opt/$APP/venv
/opt/$APP/venv/bin/pip install -r /opt/$APP/requirements.txt
chown -R root:$APP /opt/$APP
chmod -R u=rwX,g=rX,o= /opt/$APP

echo "== Etapa 5: variables de entorno y servicio"
if [ ! -f /etc/$APP.env ]; then
  read -rp "Usuario administrador [Juan Bravo]: " U; U=${U:-Juan Bravo}
  read -rsp "Contraseña del administrador: " P; echo
  printf 'DATA_DIR=/var/lib/%s\nADMIN_USER=%s\nADMIN_PASSWORD=%s\n' "$APP" "$U" "$P" > /etc/$APP.env
fi
chown root:$APP /etc/$APP.env
chmod 640 /etc/$APP.env
cp "$ORIGEN"/deploy/$APP.service /etc/systemd/system/$APP.service
systemctl daemon-reload
systemctl enable --now $APP
sleep 3
curl -s http://127.0.0.1:8000/api/health; echo

echo "== Etapa 6: nginx"
cp "$ORIGEN"/deploy/nginx-$APP /etc/nginx/sites-available/$APP
ln -sf /etc/nginx/sites-available/$APP /etc/nginx/sites-enabled/$APP
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo "== Etapa 7: firewall"
ufw allow 22/tcp
ufw allow 80/tcp
ufw --force enable
ufw status verbose

echo "== Etapa 9: copias de seguridad"
install -m 755 "$ORIGEN"/deploy/$APP-backup /usr/local/bin/$APP-backup
sudo -u $APP /usr/local/bin/$APP-backup
echo "30 2 * * * $APP /usr/local/bin/$APP-backup 2>&1 | logger -t $APP-backup" > /etc/cron.d/$APP-backup
ls -lh /var/backups/$APP

echo
echo "Listo. Abre http://$(hostname -I | awk '{print $1}') en el navegador de tu PC."
