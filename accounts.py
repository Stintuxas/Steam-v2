import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from flask import Blueprint, flash, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from core import field, mail, one, require, write

accounts = Blueprint("accounts", __name__)
DUMMY_HASH = generate_password_hash(secrets.token_hex(24))


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(uid, email):
    token = secrets.token_urlsafe(24)
    write("DELETE FROM patvirtinimo_zetonas WHERE zaidejas=%s", uid)
    write(
        "INSERT INTO patvirtinimo_zetonas(zaidejas,kodas,galioja_iki) VALUES(%s,%s,%s)",
        uid,
        digest(token),
        now() + timedelta(minutes=30),
    )
    mail(email, "Patvirtink savo Steam 2.0 paskyrą", "Patvirtinimo kodas (galioja 30 min.):\n" + token)


@accounts.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name, email = field("name", 80), field("email", 254).lower()
        pwd, role = request.form.get("password", ""), field("role")
        require(role in ("player", "publisher"), "Pasirink paskyros tipą.")
        require(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email), "Patikrink el. pašto adresą.")
        require(10 <= len(pwd) <= 128, "Slaptažodis turi būti 10–128 simbolių.")
        uid = write(
            "INSERT INTO zaidejas(slapyvardis,elPastas,slaptazodis,role) VALUES(%s,%s,%s,%s)",
            name,
            email,
            generate_password_hash(pwd),
            role,
        )
        if role == "publisher":
            write("INSERT INTO zaidimo_leidejas(paskyra,pavadinimas) VALUES(%s,%s)", uid, name)
        issue(uid, email)
        flash("Patvirtinimo kodas išsiųstas į nurodytą paštą.")
        return redirect("/confirm")
    return render_template("account.html", mode="register")


@accounts.route("/confirm", methods=["GET", "POST"])
def confirm():
    if request.method == "POST":
        token = one("SELECT * FROM patvirtinimo_zetonas WHERE kodas=%s FOR UPDATE", digest(field("code")))
        require(
            token and not token["panaudotas"] and token["galioja_iki"] >= now(),
            "Kodas netinkamas arba nebegalioja.",
        )
        write("UPDATE patvirtinimo_zetonas SET panaudotas=1 WHERE id=%s", token["id"])
        write("UPDATE zaidejas SET patvirtinimas=1 WHERE id=%s", token["zaidejas"])
        flash("Paskyra patvirtinta. Gali prisijungti.")
        return redirect("/login")
    return render_template("account.html", mode="confirm")


@accounts.post("/resend")
def resend():
    email = field("email", 254).lower()
    u = one("SELECT id,patvirtinimas FROM zaidejas WHERE elPastas=%s FOR UPDATE", email)
    if u and not u["patvirtinimas"]:
        old = one("SELECT galioja_iki FROM patvirtinimo_zetonas WHERE zaidejas=%s", u["id"])
        if not old or old["galioja_iki"] < now() + timedelta(minutes=29):
            issue(u["id"], email)
    flash("Jei paskyra laukia patvirtinimo, patikrink paštą. Pakartoti galima po minutės.")
    return redirect("/confirm")


@accounts.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = one("SELECT * FROM zaidejas WHERE elPastas=%s FOR UPDATE", field("email", 254).lower())
        blocked = u and u["blokuota_iki"] and u["blokuota_iki"] > now()
        valid = not blocked and check_password_hash(
            u["slaptazodis"] if u else DUMMY_HASH, request.form.get("password", "")[:129]
        )
        if not valid or not u:
            if u and not blocked:
                count = (0 if u["blokuota_iki"] else u["nesekmes"]) + 1
                write(
                    "UPDATE zaidejas SET nesekmes=%s,blokuota_iki=%s WHERE id=%s",
                    count,
                    now() + timedelta(minutes=5) if count >= 5 else None,
                    u["id"],
                )
            flash("Prisijungti nepavyko. Patikrink duomenis arba pabandyk vėliau.")
            return redirect("/login")
        require(u["patvirtinimas"], "Patvirtink el. paštą prieš prisijungdamas.")
        write("UPDATE zaidejas SET nesekmes=0,blokuota_iki=NULL WHERE id=%s", u["id"])
        session.clear()
        session.permanent = True
        session["uid"] = u["id"]
        return redirect("/manage" if u["role"] != "player" else "/")
    return render_template("account.html", mode="login")


@accounts.post("/logout")
def logout():
    session.clear()
    return redirect("/")
