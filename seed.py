"""Initial demonstration data. Re-running startup preserves user data."""

import os
from werkzeug.security import generate_password_hash
from core import connect

GAMES = [
    (
        "Ember Vale",
        "Nuotykių",
        "19.99",
        "Keliauk per saulėlydžio nutviekstus kalnus ir surask dingusios ekspedicijos pėdsakus.",
        8,
    ),
    ("Mossbound", "Strategijos", "12.49", "Augink miško gyvenvietę ir paskirstyk ribotus jos išteklius.", 4),
    ("Neon Relay", "Lenktynių", "14.99", "Lenktyniauk naktinio miesto trasose ir gerink rato laiką.", 16),
    ("Dune Atlas", "Strategijos", "9.99", "Planuok karavanų maršrutus tarp dykumos miestų.", 8),
    ("Frostline", "Nuotykių", "16.49", "Tyrinėk sustingusią šiaurę ir atrask kelią per ledyną.", 8),
    ("Midnight Signal", "Galvosūkių", "7.99", "Iššifruok naktį pasigirstančius radijo signalus.", 4),
    ("Echo Station", "Galvosūkių", "8.49", "Atkurk signalą nutolusioje kosmoso stotyje.", 8),
]


def seed():
    with connect() as db, db.cursor() as c:
        c.execute("SELECT COUNT(*) n FROM zaidejas")
        if c.fetchone()["n"]:
            return
        pwd = generate_password_hash(os.environ["DEMO_PASSWORD"])
        ids = {}
        for role, name in [
            ("admin", "Administratorius"),
            ("publisher", "Švyturio studija"),
            ("player", "Austėja"),
        ]:
            c.execute(
                "INSERT INTO zaidejas(slapyvardis,elPastas,slaptazodis,role,patvirtinimas) VALUES(%s,%s,%s,%s,1)",
                (name, role + "@steam.test", pwd, role),
            )
            ids[role] = c.lastrowid
        c.execute(
            "INSERT INTO zaidimo_leidejas(paskyra,pavadinimas) VALUES(%s,%s)",
            (ids["publisher"], "Švyturio studija"),
        )
        pub = c.lastrowid
        for i, (name, genre, price, desc, ram) in enumerate(GAMES):
            c.execute(
                """INSERT INTO zaidimas(leidejas,pavadinimas,zanras,kaina,aprasas,kurejas,isleidimoData,amziausRiba,virselis,busena)
                         VALUES(%s,%s,%s,%s,%s,%s,%s,7,%s,%s)""",
                (
                    pub,
                    name,
                    genre,
                    price,
                    desc,
                    "Švyturio studija",
                    f"2026-10-{25-i:02}",
                    i % 6,
                    "approved" if i < 6 else "pending",
                ),
            )
            gid = c.lastrowid
            for kind, tier in [("min", 1), ("rec", 2)]:
                c.execute(
                    "INSERT INTO sistemos_reikalavimai(zaidimas,tipas,cpu,gpu,ramGB,diskoGB,os) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                    (gid, kind, tier, tier, ram * tier, 20 * tier, "Windows"),
                )
        c.execute(
            "INSERT INTO forumas(zaidejas,pavadinimas,aprasymas) VALUES(%s,%s,%s)",
            (
                ids["player"],
                "Kur veda šiaurinis takas?",
                "Ar kas nors radote apžvalgos aikštelę „Ember Vale“ šiaurėje?",
            ),
        )
        db.commit()


if __name__ == "__main__":
    seed()
