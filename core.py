import os
import secrets
from functools import wraps
from decimal import Decimal, InvalidOperation

import pymysql
from flask import abort, g, request, session


def connect():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "steam"),
        password=os.environ["DB_PASSWORD"],
        database=os.getenv("DB_NAME", "steam2"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        init_command="SET time_zone='+00:00', SESSION transaction_isolation='READ-COMMITTED'",
    )


def db():
    if "conn" not in g:
        g.conn = connect()
    return g.conn


def rows(sql, *args):
    with db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def one(sql, *args):
    data = rows(sql, *args)
    return data[0] if data else None


def write(sql, *args):
    with db().cursor() as cur:
        cur.execute(sql, args)
        return cur.lastrowid


def must(row):
    if not row:
        abort(404)
    return row


class Problem(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Problem(message)


def field(name, limit=120):
    value = request.form.get(name, "").strip()
    require(0 < len(value) <= limit, "Patikrink laukų ilgį ir užpildyk privalomus laukus.")
    return value


def number(name, lo, hi):
    try:
        n = int(field(name))
    except ValueError:
        raise Problem("Įvesk sveikąjį skaičių.")
    require(lo <= n <= hi, "Skaičius nepatenka į leidžiamą intervalą.")
    return n


def money_input(name):
    try:
        n = Decimal(field(name))
    except InvalidOperation:
        raise Problem("Patikrink kainą.")
    require(
        n.is_finite() and 0 <= n <= 99999 and n == n.quantize(Decimal(".01")), "Kainą įvesk centų tikslumu."
    )
    return n


def access(*roles):
    def decorate(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not g.user or (roles and g.user["role"] not in roles):
                abort(403)
            return fn(*args, **kwargs)

        return wrapper

    return decorate


def csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def lock_user():
    one("SELECT id FROM zaidejas WHERE id=%s FOR UPDATE", g.user["id"])


def mail(to, subject, body, purchase=None, refund=None):
    write(
        "INSERT INTO pranesimas(gavejoElPastas,tema,turinys,pirkimas,grazinimas) VALUES(%s,%s,%s,%s,%s)",
        to,
        subject,
        body,
        purchase,
        refund,
    )
