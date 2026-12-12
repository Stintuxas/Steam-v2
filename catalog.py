from datetime import date
from difflib import SequenceMatcher
from flask import Blueprint, abort, flash, g, redirect, render_template, request
from core import Problem, access, field, money_input, must, number, one, require, rows, write

catalog = Blueprint("catalog", __name__)
CPU = ["Intel i3-6100", "Intel i5-8400", "AMD Ryzen 5 3600", "AMD Ryzen 5 7600", "AMD Ryzen 7 7800X3D"]
GPU = ["Intel HD 530", "GeForce GTX 1050", "GeForce GTX 1660", "GeForce RTX 3060", "GeForce RTX 4070"]
OS = ["Windows", "Linux", "macOS"]
SELECT_GAME = "SELECT z.*, l.pavadinimas AS leidykla,l.paskyra FROM zaidimas z JOIN zaidimo_leidejas l ON l.id=z.leidejas "


def visible_game(gid):
    game = must(one(SELECT_GAME + "WHERE z.id=%s", gid))
    if game["busena"] != "approved":
        if not g.user or not (
            g.user["role"] == "admin"
            or g.user["id"] == game["paskyra"]
            or one("SELECT id FROM bibliotekos_irasas WHERE zaidejas=%s AND zaidimas=%s", g.user["id"], gid)
        ):
            abort(404)
    return game


@catalog.get("/")
@catalog.get("/wish")
@catalog.get("/recommend")
@catalog.get("/library")
def listing():
    mode = {"/": "store", "/wish": "wish", "/recommend": "recommend", "/library": "library"}[request.path]
    if mode != "store" and (not g.user or g.user["role"] != "player"):
        abort(403)
    uid = g.user["id"] if g.user else 0
    if mode == "library":
        games = rows(
            """SELECT z.*,b.zaistaSekundziu,b.pridetas FROM bibliotekos_irasas b
                        JOIN zaidimas z ON b.zaidimas=z.id WHERE b.zaidejas=%s ORDER BY b.pridetas DESC,z.id""",
            uid,
        )
    elif mode == "wish":
        games = rows(
            """SELECT z.*,n.prioritetas,n.norimaKaina FROM noru_saraso_irasas n JOIN zaidimas z ON z.id=n.zaidimas
                        WHERE n.zaidejas=%s AND z.busena='approved' ORDER BY n.prioritetas,n.pridetas DESC,z.id""",
            uid,
        )
    else:
        games = rows("SELECT * FROM zaidimas WHERE busena='approved' ORDER BY isleidimoData DESC,id")
    if mode == "recommend":
        owned = rows(
            "SELECT z.id,z.zanras,b.zaistaSekundziu FROM bibliotekos_irasas b JOIN zaidimas z ON z.id=b.zaidimas WHERE b.zaidejas=%s",
            uid,
        )
        wished = rows(
            "SELECT z.id,z.zanras,n.prioritetas FROM noru_saraso_irasas n JOIN zaidimas z ON z.id=n.zaidimas WHERE n.zaidejas=%s",
            uid,
        )
        popular = {
            r["zaidimas"]: r["n"]
            for r in rows("SELECT zaidimas,COUNT(*) n FROM bibliotekos_irasas GROUP BY zaidimas")
        }
        games = [v for v in games if v["id"] not in {x["id"] for x in owned}]
        for v in games:
            score = sum(3 + min(x["zaistaSekundziu"] // 3600, 3) for x in owned if x["zanras"] == v["zanras"])
            interests = sum(6 - x["prioritetas"] for x in wished if x["zanras"] == v["zanras"])
            v["score"] = score + interests + min(popular.get(v["id"], 0), 3)
            v["reason"] = (
                "Pagal žaistus žanrus"
                if score
                else (
                    "Pagal norų sąrašą"
                    if interests
                    else "Populiaru tarp žaidėjų" if popular.get(v["id"]) else "Atrask naują žaidimą"
                )
            )
        games.sort(key=lambda x: -x["score"])
    genres = sorted({v["zanras"] for v in games})
    q, genre, sort = (request.args.get(k, "") for k in ("q", "genre", "sort"))
    featured = games[0] if games and mode == "store" and not (q or genre or sort) else None
    candidates = [v for v in games if not genre or v["zanras"] == genre]
    games = [v for v in candidates if q.casefold() in v["pavadinimas"].casefold()]
    similar = False
    if not games and q and mode in ("store", "library"):
        ranked = sorted(
            (
                (SequenceMatcher(None, q[:120].casefold(), v["pavadinimas"].casefold()).ratio(), v)
                for v in candidates
            ),
            key=lambda pair: -pair[0],
        )
        games = [v for ratio, v in ranked if ratio >= 0.55][:5]
        similar = bool(games)
    keys = {
        "price": lambda x: x["kaina"],
        "name": lambda x: x["pavadinimas"].casefold(),
        "new": lambda x: -x["isleidimoData"].toordinal(),
    }
    if mode == "library":
        keys["time"] = lambda x: -x["zaistaSekundziu"]
    if sort in keys:
        games.sort(key=keys[sort])
    return render_template(
        "listing.html", mode=mode, games=games, genres=genres, featured=featured, similar=similar
    )


def hardware(prefix=""):
    os_name = field(prefix + "os")
    require(os_name in OS, "Pasirink palaikomą operacinę sistemą.")
    return dict(
        cpu=number(prefix + "cpu", 1, 5),
        gpu=number(prefix + "gpu", 1, 5),
        ramGB=number(prefix + "ramGB", 1, 2048),
        diskoGB=number(prefix + "diskoGB", 1, 100000),
        os=os_name,
    )


def specs(gid):
    return rows("SELECT * FROM sistemos_reikalavimai WHERE zaidimas=%s ORDER BY tipas", gid)


def hardware_result(device, reqs):
    labels = {
        "cpu": "Procesorius",
        "gpu": "Vaizdo plokštė",
        "ramGB": "RAM",
        "diskoGB": "Laisva vieta",
        "os": "Operacinė sistema",
    }
    result = []
    for req in reqs:
        missing = [
            label
            for key, label in labels.items()
            if (device[key] != req[key] if key == "os" else device[key] < req[key])
        ]
        result.append((req["tipas"], missing))
    return result


@catalog.route("/game/<int:gid>", methods=["GET"])
def detail(gid):
    game = visible_game(gid)
    uid = g.user["id"] if g.user else 0
    owned = one("SELECT * FROM bibliotekos_irasas WHERE zaidejas=%s AND zaidimas=%s", uid, gid)
    wish = one("SELECT id FROM noru_saraso_irasas WHERE zaidejas=%s AND zaidimas=%s", uid, gid)
    cart = one("SELECT id FROM krepselio_irasas WHERE zaidejas=%s AND zaidimas=%s", uid, gid)
    reviews = rows(
        "SELECT a.*,u.slapyvardis FROM zaidimo_apzvalga a JOIN zaidejas u ON u.id=a.zaidejas WHERE zaidimas=%s ORDER BY atnaujinta DESC",
        gid,
    )
    return render_template(
        "game.html",
        game=game,
        owned=owned,
        wish=wish,
        cart=cart,
        reviews=reviews,
        reqs=specs(gid),
        cpu=CPU,
        gpu=GPU,
    )


@catalog.route("/device/<int:gid>", methods=["POST", "GET"])
@access("player")
def device(gid):
    game = visible_game(gid)
    uid = g.user["id"]
    if request.method == "POST":
        d = hardware()
        write(
            "REPLACE INTO irenginys(zaidejas,cpu,gpu,ramGB,diskoGB,os) VALUES(%s,%s,%s,%s,%s,%s)",
            uid,
            *d.values()
        )
        return redirect(request.path)
    saved = one("SELECT * FROM irenginys WHERE zaidejas=%s", uid)
    reqs = specs(gid)
    return render_template(
        "device.html",
        game=game,
        saved=saved,
        reqs=reqs,
        result=hardware_result(saved, reqs) if saved else [],
        cpu=CPU,
        gpu=GPU,
        systems=OS,
    )


@catalog.get("/manage")
@access("admin", "publisher")
def manage():
    games = (
        rows(SELECT_GAME + "ORDER BY z.id DESC")
        if g.user["role"] == "admin"
        else rows(SELECT_GAME + "WHERE l.paskyra=%s ORDER BY z.id DESC", g.user["id"])
    )
    return render_template("manage.html", games=games)


@catalog.route("/submit", methods=["GET", "POST"])
@access("publisher")
def submit():
    if request.method == "POST":
        lo, hi = hardware("min_"), hardware("rec_")
        require(
            not hardware_result(hi, [dict(lo, tipas="min")])[0][1],
            "Rekomenduojami reikalavimai turi atitikti arba viršyti minimalius.",
        )
        try:
            release = date.fromisoformat(field("release"))
        except ValueError:
            raise Problem("Patikrink išleidimo datą.")
        publisher = must(one("SELECT id FROM zaidimo_leidejas WHERE paskyra=%s", g.user["id"]))
        gid = write(
            """INSERT INTO zaidimas(leidejas,pavadinimas,aprasas,zanras,kaina,kurejas,isleidimoData,amziausRiba,virselis)
                       VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            publisher["id"],
            field("name"),
            field("body", 2000),
            field("genre", 50),
            money_input("price"),
            field("developer", 100),
            release,
            number("age", 0, 18),
            number("art", 0, 5),
        )
        for kind, spec in [("min", lo), ("rec", hi)]:
            write(
                "INSERT INTO sistemos_reikalavimai(zaidimas,tipas,cpu,gpu,ramGB,diskoGB,os) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                gid,
                kind,
                *spec.values()
            )
        flash("Žaidimas pateiktas administratoriui.")
        return redirect("/manage")
    return render_template("submit.html", cpu=CPU, gpu=GPU, systems=OS)


@catalog.post("/manage/<int:gid>/<action>")
@access("admin", "publisher")
def decision(gid, action):
    game = must(one(SELECT_GAME + "WHERE z.id=%s FOR UPDATE", gid))
    if g.user["role"] != "admin" and (action != "remove" or game["paskyra"] != g.user["id"]):
        abort(403)
    require(
        action in ("approve", "reject", "remove") and game["busena"] != "removed", "Veiksmas nebegalimas."
    )
    reason = field("reason", 255) if action == "reject" else None
    if action != "remove":
        require(game["busena"] == "pending", "Sprendimas jau priimtas.")
    if action == "approve":
        require(
            len(specs(gid)) == 2 and game["aprasas"].strip() and game["kaina"] >= 0,
            "Nepakanka žaidimo duomenų.",
        )
        require(
            not one(
                "SELECT id FROM zaidimas WHERE pavadinimas=%s AND busena='approved' AND id<>%s FOR UPDATE",
                game["pavadinimas"],
                gid,
            ),
            "Šis pavadinimas jau paskelbtas.",
        )
    if action == "remove":
        write("DELETE FROM krepselio_irasas WHERE zaidimas=%s", gid)
        write("DELETE FROM noru_saraso_irasas WHERE zaidimas=%s", gid)
    write(
        "UPDATE zaidimas SET busena=%s,tikrino=%s,sprendimas=%s,sprendimo_data=UTC_TIMESTAMP() WHERE id=%s",
        {"approve": "approved", "reject": "rejected", "remove": "removed"}[action],
        g.user["id"],
        reason,
        gid,
    )
    flash("Sprendimas įrašytas.")
    return redirect("/manage")
