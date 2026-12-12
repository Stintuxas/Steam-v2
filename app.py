import os
import secrets
from pathlib import Path
from datetime import timedelta
import pymysql
from flask import Flask, abort, g, render_template, request, session
from werkzeug.exceptions import HTTPException
from core import Problem, csrf, one

app = Flask(__name__)


def secret_key():
    if os.getenv("APP_SECRET"):
        return os.environ["APP_SECRET"]
    path = Path(app.instance_path) / "session.key"
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        with path.open("xb") as key:
            os.chmod(path, 0o600)
            key.write(secrets.token_bytes(32))
    return path.read_bytes()


app.config.update(
    SECRET_KEY=secret_key(),
    MAX_CONTENT_LENGTH=64 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("HTTPS_ONLY") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)
app.jinja_env.globals["csrf"] = csrf
app.jinja_env.filters["eur"] = lambda n: f"{n:.2f} €".replace(".", ",")


@app.before_request
def identify():
    g.user = None
    if request.endpoint == "static":
        return
    if "uid" in session:
        g.user = one(
            "SELECT id,slapyvardis,elPastas,role,demoLikutis FROM zaidejas WHERE id=%s AND patvirtinimas=1",
            session["uid"],
        )
    if request.method == "POST" and (
        "csrf" not in session
        or not secrets.compare_digest(request.form.get("csrf", "").encode(), session["csrf"].encode())
    ):
        abort(403)


@app.after_request
def finish(response):
    if "conn" in g:
        if response.status_code < 400:
            g.conn.commit()
        else:
            g.conn.rollback()
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.teardown_appcontext
def close(error):
    if "conn" in g:
        g.conn.close()


@app.errorhandler(Problem)
def invalid(error):
    return render_template("error.html", msg=str(error)), 422


@app.errorhandler(pymysql.IntegrityError)
def duplicate(error):
    return render_template("error.html", msg="Įrašas jau egzistuoja arba susiję duomenys pasikeitė."), 409


@app.errorhandler(pymysql.OperationalError)
def database_error(error):
    if error.args[0] in (1205, 1213):
        return (
            render_template(
                "error.html", msg="Kitas veiksmas pakeitė duomenis. Atnaujink puslapį ir pakartok."
            ),
            409,
        )
    app.logger.exception("Duomenų bazės užklausa nepavyko")
    return render_template("error.html", msg="Laikinai nepavyko susisiekti su duomenų baze."), 503


@app.errorhandler(HTTPException)
def http_error(error):
    msg = {
        403: "Šiam veiksmui reikia tinkamos paskyros ir galiojančios formos.",
        404: "Įrašo arba puslapio nerasta.",
        405: "Neleistinas veiksmas.",
    }
    return render_template("error.html", msg=msg.get(error.code, "Nepavyko apdoroti užklausos.")), error.code


from accounts import accounts
from catalog import catalog
from commerce import commerce
from community import community

for module in (accounts, catalog, commerce, community):
    app.register_blueprint(module)
