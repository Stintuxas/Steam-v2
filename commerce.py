import hashlib
import secrets
from datetime import timedelta
from flask import Blueprint, abort, flash, g, redirect, render_template, request
from accounts import now
from core import access, money_input, number, field, lock_user, mail, must, one, require, rows, write

commerce = Blueprint("commerce", __name__)


@commerce.post("/list/<kind>/<int:gid>/<action>")
@access("player")
def change_list(kind, gid, action):
    tables = {"cart": "krepselio_irasas", "wish": "noru_saraso_irasas"}
    if kind not in tables or action not in ("add", "remove"):
        abort(404)
    lock_user()
    uid = g.user["id"]
    game = must(one("SELECT busena FROM zaidimas WHERE id=%s FOR UPDATE", gid))
    table = tables[kind]
    if action == "add":
        require(game["busena"] == "approved", "Žaidimas nebeparduodamas.")
        require(
            not one("SELECT id FROM bibliotekos_irasas WHERE zaidejas=%s AND zaidimas=%s", uid, gid),
            "Žaidimą jau turi.",
        )
        if not one(f"SELECT id FROM {table} WHERE zaidejas=%s AND zaidimas=%s", uid, gid):
            write(f"INSERT INTO {table}(zaidejas,zaidimas) VALUES(%s,%s)", uid, gid)
    else:
        write(f"DELETE FROM {table} WHERE zaidejas=%s AND zaidimas=%s", uid, gid)
    return redirect("/" + kind if action == "remove" else f"/game/{gid}")


@commerce.post("/wish/<int:gid>/preferences")
@access("player")
def wishlist_preferences(gid):
    lock_user()
    uid = g.user["id"]
    must(one("SELECT id FROM noru_saraso_irasas WHERE zaidejas=%s AND zaidimas=%s", uid, gid))
    limit = money_input("target") if request.form.get("target", "").strip() else None
    write(
        "UPDATE noru_saraso_irasas SET prioritetas=%s,norimaKaina=%s WHERE zaidejas=%s AND zaidimas=%s",
        number("priority", 1, 5),
        limit,
        uid,
        gid,
    )
    return redirect("/wish")


def basket(lock=False):
    return rows(
        """SELECT c.id AS entry,z.id,z.pavadinimas,z.kaina,z.busena FROM krepselio_irasas c
                   JOIN zaidimas z ON z.id=c.zaidimas WHERE c.zaidejas=%s ORDER BY z.id"""
        + (" FOR UPDATE" if lock else ""),
        g.user["id"],
    )


def quote(items):
    return hashlib.sha256(
        "|".join(f"{r['entry']}:{r['id']}:{r['kaina']}" for r in items).encode()
    ).hexdigest()


@commerce.get("/cart")
@access("player")
def cart():
    items = basket()
    return render_template("cart.html", items=items, total=sum(r["kaina"] for r in items), quote=quote(items))


@commerce.post("/buy")
@access("player")
def buy():
    lock_user()
    items = basket(True)
    require(
        items and quote(items) == request.form.get("quote"),
        "Krepšelis pasikeitė. Patikrink jo turinį iš naujo.",
    )
    require(all(r["busena"] == "approved" for r in items), "Krepšelyje yra nebeparduodamas žaidimas.")
    require(
        request.form.get("bank") == "accept", "Demonstracinis bankas atmetė mokėjimą. Krepšelis išsaugotas."
    )
    uid = g.user["id"]
    total = sum(r["kaina"] for r in items)
    balance = one("SELECT demoLikutis FROM zaidejas WHERE id=%s", uid)["demoLikutis"]
    require(balance >= total, "Demonstracinėje sąskaitoje nepakanka lėšų.")
    write("UPDATE zaidejas SET demoLikutis=demoLikutis-%s WHERE id=%s", total, uid)
    order = write("INSERT INTO pirkimas(zaidejas,bendraSuma) VALUES(%s,%s)", uid, total)
    for r in items:
        line = write(
            "INSERT INTO pirkimo_eilute(pirkimas,zaidimas,galutineKaina,vienetoKaina,licencijosRaktas) VALUES(%s,%s,%s,%s,%s)",
            order,
            r["id"],
            r["kaina"],
            r["kaina"],
            secrets.token_hex(16),
        )
        write("INSERT INTO bibliotekos_irasas(zaidejas,zaidimas,eilute) VALUES(%s,%s,%s)", uid, r["id"], line)
        write("DELETE FROM noru_saraso_irasas WHERE zaidejas=%s AND zaidimas=%s", uid, r["id"])
    write("DELETE FROM krepselio_irasas WHERE zaidejas=%s", uid)
    mail(
        g.user["elPastas"],
        f"Pirkimas Nr. {order}",
        f"Suma {total} EUR. Į biblioteką įtraukta: " + ", ".join(r["pavadinimas"] for r in items),
        order,
    )
    flash(f"Pirkimas Nr. {order} patvirtintas. Žaidimai jau bibliotekoje.")
    return redirect("/orders")


@commerce.get("/orders")
@access("player")
def orders():
    data = rows(
        """SELECT p.id AS nr,p.pateiktas,p.bendraSuma,p.busena,e.id,e.galutineKaina,e.aktyvuota,z.pavadinimas,
                   r.priezastis FROM pirkimas p JOIN pirkimo_eilute e ON e.pirkimas=p.id JOIN zaidimas z ON z.id=e.zaidimas
                   LEFT JOIN grazinimas r ON r.eilute=e.id AND r.busena='approved' WHERE p.zaidejas=%s ORDER BY p.id DESC,e.id""",
        g.user["id"],
    )
    attempts = rows(
        """SELECT r.*,z.pavadinimas FROM grazinimas r JOIN pirkimo_eilute e ON e.id=r.eilute
                       JOIN pirkimas p ON p.id=e.pirkimas JOIN zaidimas z ON z.id=e.zaidimas
                       WHERE p.zaidejas=%s AND r.busena<>'approved' ORDER BY r.id DESC""",
        g.user["id"],
    )
    return render_template("orders.html", items=data, attempts=attempts)


@commerce.post("/refund/<int:line>")
@access("player")
def refund(line):
    lock_user()
    uid = g.user["id"]
    r = must(
        one(
            """SELECT e.*,p.pateiktas FROM pirkimo_eilute e JOIN pirkimas p ON p.id=e.pirkimas
                    WHERE e.id=%s AND p.zaidejas=%s FOR UPDATE""",
            line,
            uid,
        )
    )
    require(r["aktyvuota"], "Ši licencija jau grąžinta.")
    b = must(one("SELECT * FROM bibliotekos_irasas WHERE eilute=%s AND zaidejas=%s FOR UPDATE", line, uid))
    reason = field("reason", 255)
    decision, note = "approved", ""
    if b["sesijosPradzia"]:
        decision, note = "declined", "Pirmiausia baik žaidimo sesiją."
    elif now() - r["pateiktas"] > timedelta(days=14) or b["zaistaSekundziu"] >= 7200:
        decision, note = "declined", "Grąžinti galima per 14 dienų, jei žaista mažiau nei 2 valandas."
    elif request.form.get("bank") == "decline":
        decision, note = "failed", "Demonstracinis bankas atmetė grąžinimą. Galima bandyti dar kartą."
    if decision != "approved":
        write(
            "INSERT INTO grazinimas(eilute,priezastis,grazinamaSuma,busena,komentaras) VALUES(%s,%s,0,%s,%s)",
            line,
            reason,
            decision,
            note,
        )
        flash(note)
        return redirect("/orders")
    write("UPDATE zaidejas SET demoLikutis=demoLikutis+%s WHERE id=%s", r["galutineKaina"], uid)
    refund_id = write(
        "INSERT INTO grazinimas(eilute,priezastis,grazinamaSuma) VALUES(%s,%s,%s)",
        line,
        reason,
        r["galutineKaina"],
    )
    write("DELETE FROM bibliotekos_irasas WHERE id=%s", b["id"])
    write("UPDATE pirkimo_eilute SET aktyvuota=0 WHERE id=%s", line)
    remaining = one("SELECT COUNT(*) n FROM pirkimo_eilute WHERE pirkimas=%s AND aktyvuota=1", r["pirkimas"])
    write(
        "UPDATE pirkimas SET busena=%s WHERE id=%s",
        "partial_refund" if remaining["n"] else "refunded",
        r["pirkimas"],
    )
    mail(
        g.user["elPastas"],
        "Patvirtintas grąžinimas",
        f"Grąžinta {r['galutineKaina']} EUR per demonstracinį banką.",
        r["pirkimas"],
        refund_id,
    )
    flash("Grąžinimas patvirtintas. Licencija panaikinta.")
    return redirect("/orders")


@commerce.post("/play/<int:gid>")
@access("player")
def play(gid):
    lock_user()
    b = must(
        one(
            "SELECT * FROM bibliotekos_irasas WHERE zaidimas=%s AND zaidejas=%s FOR UPDATE", gid, g.user["id"]
        )
    )
    action = field("action")
    if action == "start":
        require(not b["sesijosPradzia"], "Sesija jau pradėta.")
        require(
            not one(
                "SELECT id FROM bibliotekos_irasas WHERE zaidejas=%s AND sesijosPradzia IS NOT NULL",
                g.user["id"],
            ),
            "Pirma baik kitą žaidimo sesiją.",
        )
        write("UPDATE bibliotekos_irasas SET sesijosPradzia=UTC_TIMESTAMP(),idiegtas=1 WHERE id=%s", b["id"])
    else:
        require(action == "stop" and b["sesijosPradzia"], "Nėra pradėtos sesijos.")
        write(
            """UPDATE bibliotekos_irasas SET zaistaSekundziu=zaistaSekundziu+GREATEST(0,TIMESTAMPDIFF(SECOND,sesijosPradzia,UTC_TIMESTAMP())),
                 paskutiniKartaZaista=UTC_TIMESTAMP(),sesijosPradzia=NULL WHERE id=%s""",
            b["id"],
        )
    return redirect(f"/game/{gid}")
