import re
import unicodedata
from flask import Blueprint, abort, flash, g, redirect, render_template, request
from core import access, field, lock_user, must, number, one, require, rows, write

community = Blueprint("community", __name__)


def moderate(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    require(
        not re.search(r"https?\s*:|www\.|\b(?:idiotas|idiote|debile|debilas)\b|(.)\1{9,}", normalized),
        "Automatinė patikra aptiko nuorodą, įžeidimą arba pasikartojantį tekstą. Pakoreguok įrašą.",
    )


@community.route("/groups", methods=["GET", "POST"])
@access("player")
def groups():
    if request.method == "POST":
        gid = write("INSERT INTO grupe(zaidejas,pavadinimas) VALUES(%s,%s)", g.user["id"], field("name", 80))
        return redirect(f"/groups/{gid}")
    return render_template(
        "groups.html", groups=rows("SELECT * FROM grupe WHERE zaidejas=%s ORDER BY pavadinimas", g.user["id"])
    )


@community.route("/groups/<int:gid>", methods=["GET", "POST"])
@access("player")
def group(gid):
    uid = g.user["id"]
    if request.method == "POST":
        lock_user()
    group = must(one("SELECT * FROM grupe WHERE id=%s AND zaidejas=%s", gid, uid))
    if request.method == "POST":
        act = field("action")
        if act == "rename":
            write("UPDATE grupe SET pavadinimas=%s WHERE id=%s", field("name", 80), gid)
        elif act == "delete":
            write("DELETE FROM grupe WHERE id=%s", gid)
            return redirect("/groups")
        elif act in ("add", "remove"):
            bid = number("entry", 1, 2147483647)
            must(one("SELECT id FROM bibliotekos_irasas WHERE id=%s AND zaidejas=%s", bid, uid))
            if act == "add":
                write("INSERT INTO grupes_irasas(grupe,biblioteka) VALUES(%s,%s)", gid, bid)
            else:
                write("DELETE FROM grupes_irasas WHERE grupe=%s AND biblioteka=%s", gid, bid)
        else:
            abort(404)
        return redirect(request.path)
    lib = rows(
        """SELECT b.id,z.id AS gid,z.pavadinimas,gi.grupe FROM bibliotekos_irasas b JOIN zaidimas z ON z.id=b.zaidimas
                  LEFT JOIN grupes_irasas gi ON gi.biblioteka=b.id AND gi.grupe=%s WHERE b.zaidejas=%s ORDER BY z.pavadinimas""",
        gid,
        uid,
    )
    return render_template("groups.html", group=group, lib=lib)


@community.get("/forum")
def forums():
    q = request.args.get("q", "").strip()
    data = rows(
        """SELECT f.*,u.slapyvardis FROM forumas f JOIN zaidejas u ON u.id=f.zaidejas
                   WHERE LOCATE(%s,f.pavadinimas)>0 OR LOCATE(%s,f.aprasymas)>0 OR EXISTS
                   (SELECT 1 FROM forumo_irasas i WHERE i.forumas=f.id AND LOCATE(%s,i.turinys)>0) ORDER BY f.id DESC""",
        q,
        q,
        q,
    )
    return render_template("forum.html", forums=data)


@community.post("/forum")
@access("player")
def create_forum():
    name, body = field("name"), field("body", 2000)
    moderate(name + " " + body)
    fid = write(
        "INSERT INTO forumas(zaidejas,pavadinimas,aprasymas) VALUES(%s,%s,%s)", g.user["id"], name, body
    )
    return redirect(f"/forum/{fid}")


@community.route("/forum/<int:fid>", methods=["GET", "POST"])
def topic(fid):
    f = must(
        one(
            "SELECT f.*,u.slapyvardis FROM forumas f JOIN zaidejas u ON u.id=f.zaidejas WHERE f.id=%s"
            + (" FOR UPDATE" if request.method == "POST" else ""),
            fid,
        )
    )
    manage = g.user and (g.user["id"] == f["zaidejas"] or g.user["role"] == "admin")
    if request.method == "POST":
        action = field("action")
        if action == "reply":
            if not g.user or g.user["role"] != "player":
                abort(403)
            require(not f["uzrakintas"], "Diskusija užrakinta.")
            body = field("body", 2000)
            moderate(body)
            write(
                "INSERT INTO forumo_irasas(forumas,zaidejas,turinys) VALUES(%s,%s,%s)",
                fid,
                g.user["id"],
                body,
            )
        elif not manage:
            abort(403)
        elif action == "edit":
            name, body = field("name"), field("body", 2000)
            moderate(name + " " + body)
            write("UPDATE forumas SET pavadinimas=%s,aprasymas=%s WHERE id=%s", name, body, fid)
        elif action == "lock" and g.user["role"] == "admin":
            write("UPDATE forumas SET uzrakintas=NOT uzrakintas WHERE id=%s", fid)
        elif action == "delete":
            write("DELETE FROM forumas WHERE id=%s", fid)
            return redirect("/forum")
        else:
            abort(403)
        return redirect(request.path)
    posts = rows(
        "SELECT i.*,u.slapyvardis FROM forumo_irasas i JOIN zaidejas u ON u.id=i.zaidejas WHERE forumas=%s ORDER BY i.id",
        fid,
    )
    return render_template("forum.html", topic=f, posts=posts, manage=manage)


@community.post("/review/<int:gid>")
@access("player")
def review(gid):
    lock_user()
    uid = g.user["id"]
    must(one("SELECT id FROM bibliotekos_irasas WHERE zaidejas=%s AND zaidimas=%s", uid, gid))
    rating, body = number("rating", 1, 5), field("body", 500)
    moderate(body)
    write(
        """INSERT INTO zaidimo_apzvalga(zaidejas,zaidimas,ivertinimas,komentaras) VALUES(%s,%s,%s,%s)
             ON DUPLICATE KEY UPDATE ivertinimas=%s,komentaras=%s,atnaujinta=UTC_TIMESTAMP()""",
        uid,
        gid,
        rating,
        body,
        rating,
        body,
    )
    flash("Apžvalga išsaugota.")
    return redirect(f"/game/{gid}")
