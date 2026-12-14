import os
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import (Flask, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

DATA_DIR = os.environ.get("DATA_DIR", ".")
ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
DB_PATH = os.path.join(DATA_DIR, "data.db")

app = Flask(__name__)


def cargar_clave_secreta():
    """La clave que firma las cookies de sesión. Se guarda en DATA_DIR para que
    todos los workers de gunicorn usen la misma y sobreviva a reinicios."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    os.makedirs(DATA_DIR, exist_ok=True)
    ruta = os.path.join(DATA_DIR, "secret.key")
    try:
        fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(os.urandom(32).hex())
    except FileExistsError:
        pass
    with open(ruta) as f:
        return f.read().strip()


app.secret_key = cargar_clave_secreta()


# ---------- Base de datos ----------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS planes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL UNIQUE,
            precio REAL NOT NULL,
            duracion_dias INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS socios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            cedula TEXT NOT NULL UNIQUE,
            telefono TEXT,
            plan_id INTEGER NOT NULL REFERENCES planes(id) ON DELETE RESTRICT,
            fecha_inicio TEXT NOT NULL
        );
    """)
    if db.execute("SELECT COUNT(*) FROM planes").fetchone()[0] == 0:
        db.executemany(
            "INSERT OR IGNORE INTO planes (nombre, precio, duracion_dias) VALUES (?, ?, ?)",
            [("Mensual", 25.0, 30), ("Trimestral", 65.0, 90), ("Anual", 220.0, 365)],
        )
    db.commit()
    db.close()


init_db()


# ---------- Sesión ----------

def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            flash("Inicia sesión como administrador para hacer cambios.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario = request.form.get("usuario", "").strip()
        clave = request.form.get("clave", "")
        if not ADMIN_PASSWORD:
            flash("El servidor no tiene ADMIN_PASSWORD configurada.", "error")
        elif usuario == ADMIN_USER and clave == ADMIN_PASSWORD:
            session["admin"] = usuario
            flash(f"Bienvenido, {usuario}.", "ok")
            destino = request.args.get("next", "")
            return redirect(destino if destino.startswith("/") else url_for("index"))
        else:
            flash("Usuario o contraseña incorrectos.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada.", "ok")
    return redirect(url_for("index"))


# ---------- Socios (CRUD) ----------

def vencimiento(socio):
    inicio = date.fromisoformat(socio["fecha_inicio"])
    return inicio + timedelta(days=socio["duracion_dias"])


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    sql = """SELECT s.*, p.nombre AS plan, p.duracion_dias
             FROM socios s JOIN planes p ON p.id = s.plan_id"""
    params = ()
    if q:
        sql += " WHERE s.nombre LIKE ? OR s.cedula LIKE ?"
        params = (f"%{q}%", f"%{q}%")
    filas = get_db().execute(sql + " ORDER BY s.nombre", params).fetchall()
    hoy = date.today()
    socios = []
    for f in filas:
        vence = vencimiento(f)
        socios.append({**dict(f), "vence": vence.isoformat(), "al_dia": vence >= hoy})
    return render_template("index.html", socios=socios, q=q)


def leer_form_socio():
    datos = {k: request.form.get(k, "").strip()
             for k in ("nombre", "cedula", "telefono", "plan_id", "fecha_inicio")}
    errores = []
    if len(datos["nombre"]) < 3:
        errores.append("El nombre debe tener al menos 3 letras.")
    if not (datos["cedula"].isdigit() and len(datos["cedula"]) == 10):
        errores.append("La cédula debe tener 10 dígitos.")
    try:
        date.fromisoformat(datos["fecha_inicio"])
    except ValueError:
        errores.append("La fecha de inicio no es válida.")
    if not datos["plan_id"].isdigit():
        errores.append("Elige un plan.")
    return datos, errores


@app.route("/socios/nuevo", methods=["GET", "POST"])
@login_required
def socio_nuevo():
    planes = get_db().execute("SELECT * FROM planes ORDER BY precio").fetchall()
    datos = {"fecha_inicio": date.today().isoformat()}
    if request.method == "POST":
        datos, errores = leer_form_socio()
        if not errores:
            try:
                get_db().execute(
                    "INSERT INTO socios (nombre, cedula, telefono, plan_id, fecha_inicio) VALUES (?,?,?,?,?)",
                    (datos["nombre"], datos["cedula"], datos["telefono"], datos["plan_id"], datos["fecha_inicio"]))
                get_db().commit()
                flash(f"Socio {datos['nombre']} registrado.", "ok")
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                errores.append("Ya existe un socio con esa cédula.")
        for e in errores:
            flash(e, "error")
    return render_template("socio_form.html", datos=datos, planes=planes, titulo="Nuevo socio")


@app.route("/socios/<int:sid>/editar", methods=["GET", "POST"])
@login_required
def socio_editar(sid):
    db = get_db()
    socio = db.execute("SELECT * FROM socios WHERE id = ?", (sid,)).fetchone()
    if socio is None:
        flash("Ese socio no existe.", "error")
        return redirect(url_for("index"))
    planes = db.execute("SELECT * FROM planes ORDER BY precio").fetchall()
    datos = dict(socio)
    if request.method == "POST":
        datos, errores = leer_form_socio()
        if not errores:
            try:
                db.execute(
                    "UPDATE socios SET nombre=?, cedula=?, telefono=?, plan_id=?, fecha_inicio=? WHERE id=?",
                    (datos["nombre"], datos["cedula"], datos["telefono"], datos["plan_id"], datos["fecha_inicio"], sid))
                db.commit()
                flash("Cambios guardados.", "ok")
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                errores.append("Ya existe otro socio con esa cédula.")
        for e in errores:
            flash(e, "error")
    return render_template("socio_form.html", datos=datos, planes=planes, titulo="Editar socio")


@app.route("/socios/<int:sid>/eliminar", methods=["POST"])
@login_required
def socio_eliminar(sid):
    db = get_db()
    db.execute("DELETE FROM socios WHERE id = ?", (sid,))
    db.commit()
    flash("Socio eliminado.", "ok")
    return redirect(url_for("index"))


# ---------- Planes ----------

@app.route("/planes", methods=["GET", "POST"])
def planes():
    db = get_db()
    if request.method == "POST":
        if not session.get("admin"):
            flash("Inicia sesión para crear planes.", "error")
            return redirect(url_for("login", next="/planes"))
        nombre = request.form.get("nombre", "").strip()
        try:
            precio = float(request.form.get("precio", ""))
            dias = int(request.form.get("duracion_dias", ""))
            if not nombre or precio < 0 or dias <= 0:
                raise ValueError
            db.execute("INSERT INTO planes (nombre, precio, duracion_dias) VALUES (?,?,?)",
                       (nombre, precio, dias))
            db.commit()
            flash(f"Plan {nombre} creado.", "ok")
        except ValueError:
            flash("Revisa el nombre, el precio y los días del plan.", "error")
        except sqlite3.IntegrityError:
            flash("Ya existe un plan con ese nombre.", "error")
        return redirect(url_for("planes"))
    lista = db.execute("""SELECT p.*, COUNT(s.id) AS socios
                          FROM planes p LEFT JOIN socios s ON s.plan_id = p.id
                          GROUP BY p.id ORDER BY p.precio""").fetchall()
    return render_template("planes.html", planes=lista)


@app.route("/planes/<int:pid>/eliminar", methods=["POST"])
@login_required
def plan_eliminar(pid):
    db = get_db()
    try:
        db.execute("DELETE FROM planes WHERE id = ?", (pid,))
        db.commit()
        flash("Plan eliminado.", "ok")
    except sqlite3.IntegrityError:
        flash("No se puede borrar un plan que tiene socios.", "error")
    return redirect(url_for("planes"))


# ---------- Salud ----------

@app.route("/api/health")
def health():
    try:
        get_db().execute("SELECT 1")
    except sqlite3.Error:
        return jsonify(ok=False), 503
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
