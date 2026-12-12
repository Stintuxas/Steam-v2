"""Integration scenarios against a fresh, explicitly selected MySQL test database."""

import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from app import app
from core import connect
from mailer import deliver
from seed import seed


def sql(statement, *args):
    with connect() as db, db.cursor() as c:
        c.execute(statement, args)
        result = c.fetchall()
        db.commit()
        return result


def scalar(statement, *args):
    return next(iter(sql(statement, *args)[0].values()))


def setUpModule():
    if not os.environ.get("DB_NAME", "").endswith("_test") or sql("SHOW TABLES"):
        raise RuntimeError("Testams reikia tuščios atskiros duomenų bazės su galūne _test.")
    for stmt in Path(__file__).with_name("schema.sql").read_text(encoding="utf-8").split(";"):
        if stmt.strip():
            sql(stmt)
    seed()


class WebTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.client.get("/login")

    def post(self, path, expected=302, client=None, **data):
        c = client or self.client
        with c.session_transaction() as s:
            data["csrf"] = s["csrf"]
        r = c.post(path, data=data)
        self.assertEqual(r.status_code, expected, (path, r.get_data(as_text=True)[-900:]))
        return r

    def login(self, role="player", client=None):
        c = client or self.client
        c.get("/login")
        self.post("/login", client=c, email=role + "@steam.test", password=os.environ["DEMO_PASSWORD"])
        c.get("/")

    def page(self, path, contains=None):
        r = self.client.get(path)
        self.assertEqual(r.status_code, 200, path)
        if contains:
            self.assertIn(contains, r.get_data(as_text=True))
        return r.get_data(as_text=True)

    def test_authentication(self):
        email = "new@demo.test"
        self.post("/register", name="Naujas", email=email, password="Tvirtas12345", role="publisher")
        self.post("/login", 422, email=email, password="Tvirtas12345")
        code = scalar("SELECT turinys FROM pranesimas WHERE gavejoElPastas=%s", email).splitlines()[-1]
        self.post("/confirm", code=code)
        self.post("/confirm", 422, code=code)
        for _ in range(5):
            self.post("/login", email=email, password="wrong")
        self.assertEqual(scalar("SELECT nesekmes FROM zaidejas WHERE elPastas=%s", email), 5)
        self.post("/login", email=email, password="Tvirtas12345")
        self.assertEqual(self.client.get("/manage").status_code, 403)
        sql(
            "UPDATE zaidejas SET blokuota_iki=DATE_SUB(UTC_TIMESTAMP(),INTERVAL 1 SECOND) WHERE elPastas=%s",
            email,
        )
        self.post("/login", email=email, password="Tvirtas12345")
        self.page("/manage")
        self.assertEqual(self.client.post("/logout").status_code, 403)
        self.post("/logout")
        self.assertEqual(self.client.get("/manage").status_code, 403)

    def test_catalog_device(self):
        self.page("/?q=Embr+Vale", "Panašūs pavadinimai")
        self.assertNotIn("Echo Station", self.page("/"))
        self.login()
        self.post("/list/wish/2/add")
        self.page("/wish", "Mossbound")
        self.post("/wish/2/preferences", priority=1, target="15.00")
        self.page("/wish", "Kaina tinkama")
        self.page("/recommend", "Pagal norų sąrašą")
        for ram, cpu, label in [
            (1, 1, "Neatitinka minimalių"),
            (8, 1, "Atitinka minimalius"),
            (32, 5, "Atitinka rekomenduojamus"),
        ]:
            self.post("/device/1", os="Windows", cpu=cpu, gpu=cpu, ramGB=ram, diskoGB=100)
            self.page("/device/1", label)
        self.post("/list/wish/2/remove")

    def test_checkout_and_refund(self):
        self.login()
        for gid in (1, 2):
            self.post(f"/list/cart/{gid}/add")
        self.post("/list/wish/1/add")
        token = re.search(r'name="quote" value="(.*?)"', self.page("/cart"))[1]
        self.post("/buy", 422, quote=token, bank="decline")
        self.assertEqual(scalar("SELECT COUNT(*) FROM pirkimas"), 0)
        self.post("/buy", 422, quote="stale", bank="accept")
        # Both requests use the same authenticated session and quoted cart.
        cookie = self.client.get_cookie("session").value

        def submit(_):
            c = app.test_client()
            c.set_cookie("session", cookie)
            with c.session_transaction() as s:
                data = dict(csrf=s["csrf"], quote=token, bank="accept")
            return c.post("/buy", data=data).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(submit, range(2))), [302, 422])
        self.assertEqual(str(scalar("SELECT bendraSuma FROM pirkimas")), "32.48")
        self.assertEqual(str(scalar("SELECT demoLikutis FROM zaidejas WHERE role='player'")), "67.52")
        self.page("/orders", "32,48")
        self.page("/library?sort=time", "Ember Vale")
        self.assertNotIn("Ember Vale", self.page("/wish"))
        self.post("/review/1", rating=5, body="Puiki istorija")
        self.page("/game/1", "Puiki istorija")
        group = self.post("/groups", name="Mano kolekcija").location
        self.post(group, action="rename", name="Nuotykiai")
        bid = scalar("SELECT id FROM bibliotekos_irasas WHERE zaidimas=1")
        self.post(group, action="add", entry=bid)
        self.post(group, action="remove", entry=bid)
        self.post(group, action="add", entry=bid)
        line = scalar("SELECT eilute FROM bibliotekos_irasas WHERE id=%s", bid)
        refund = f"/refund/{line}"
        self.post("/play/1", action="start")
        self.post(refund, reason="Pradėta sesija")
        self.post("/play/1", action="stop")
        sql("UPDATE bibliotekos_irasas SET zaistaSekundziu=7200 WHERE id=%s", bid)
        self.post(refund, reason="Laiko riba")
        sql("UPDATE bibliotekos_irasas SET zaistaSekundziu=7199 WHERE id=%s", bid)
        sql("UPDATE pirkimas SET pateiktas=DATE_SUB(UTC_TIMESTAMP(),INTERVAL 15 DAY)")
        self.post(refund, reason="Pavėluota")
        sql("UPDATE pirkimas SET pateiktas=UTC_TIMESTAMP()")
        self.post(refund, reason="Banko klaida", bank="decline")
        self.assertEqual(scalar("SELECT COUNT(*) FROM bibliotekos_irasas"), 2)
        self.assertEqual(scalar("SELECT COUNT(*) FROM grazinimas WHERE busena='declined'"), 3)
        self.post(refund, reason="Netiko")
        self.post(refund, 422, reason="Pakartota")
        self.assertEqual(scalar("SELECT COUNT(*) FROM grupes_irasas"), 0)
        self.assertEqual(scalar("SELECT busena FROM pirkimas"), "partial_refund")
        self.post("/refund/" + str(scalar("SELECT eilute FROM bibliotekos_irasas")), reason="Grąžinti viską")
        self.assertEqual(scalar("SELECT busena FROM pirkimas"), "refunded")
        self.assertEqual(str(scalar("SELECT demoLikutis FROM zaidejas WHERE role='player'")), "100.00")
        self.post(group, action="delete")
        self.page("/groups")
        self.page("/orders", "Neįvykdyti grąžinimai")

    def test_forum(self):
        self.login()
        self.post("/forum", 422, name="Reklama", body="https://test.invalid")
        topic = self.post("/forum", name="Nauja diskusija", body="Apie žaidimą").location
        self.post(topic, action="reply", body="Ieškomas atsakymas")
        self.page("/forum?q=Ieškomas", "Nauja diskusija")
        self.post(topic, action="edit", name="Atnaujinta", body="Kitas tekstas")
        admin = app.test_client()
        self.login("admin", admin)
        self.post(topic, client=admin, action="lock")
        self.post(topic, 422, action="reply", body="Užrakinta")
        self.post(topic, action="delete")
        self.assertEqual(self.client.get(topic).status_code, 404)

    def test_moderation_and_permissions(self):
        self.login("publisher")
        self.page("/submit")
        fields = dict(
            name="Bandymo žaidimas",
            body="Bandomas projektas",
            genre="Strategijos",
            price="12.34",
            developer="Studija",
            release="2026-10-10",
            age=7,
            art=2,
        )
        for prefix, tier in [("min_", 1), ("rec_", 2)]:
            fields.update(
                {
                    prefix + k: v
                    for k, v in dict(
                        os="Linux", cpu=tier, gpu=tier, ramGB=8 * tier, diskoGB=20 * tier
                    ).items()
                }
            )
        self.post("/submit", **fields)
        gid = scalar("SELECT id FROM zaidimas WHERE pavadinimas=%s", fields["name"])
        self.post(f"/manage/{gid}/approve", 403)
        self.page("/manage", "Laukia sprendimo")
        self.assertEqual(app.test_client().get(f"/game/{gid}").status_code, 404)
        self.login("admin")
        self.post(f"/manage/{gid}/approve")
        self.post(f"/manage/{gid}/approve", 422)
        self.assertEqual(app.test_client().get(f"/game/{gid}").status_code, 200)
        self.post("/manage/7/reject", reason="Papildyti aprašymą")
        self.post(f"/manage/{gid}/remove")
        self.assertEqual(app.test_client().get(f"/game/{gid}").status_code, 404)

    def test_ownership_and_insufficient_funds(self):
        self.login()
        topic = self.post("/forum", name="Privatumo bandymas", body="Diskusijos tekstas").location
        group = self.post("/groups", name="Privati grupė").location
        c = app.test_client()
        c.get("/register")
        self.post(
            "/register",
            client=c,
            name="Antras žaidėjas",
            email="other@demo.test",
            password="Kitas123456",
            role="player",
        )
        code = scalar("SELECT turinys FROM pranesimas WHERE gavejoElPastas='other@demo.test'").splitlines()[
            -1
        ]
        self.post("/confirm", client=c, code=code)
        self.post("/login", client=c, email="other@demo.test", password="Kitas123456")
        c.get("/")
        self.post(topic, 403, client=c, action="delete")
        self.post(group, 404, client=c, action="rename", name="Svetima")
        self.post("/list/cart/3/add", client=c)
        sql("UPDATE zaidejas SET demoLikutis=0 WHERE elPastas='other@demo.test'")
        quote = re.search(r'name="quote" value="(.*?)"', c.get("/cart").get_data(as_text=True))[1]
        self.post("/buy", 422, client=c, quote=quote, bank="accept")
        self.assertIn("Neon Relay", c.get("/cart").get_data(as_text=True))
        self.assertNotIn("Neon Relay", c.get("/library").get_data(as_text=True))

    def test_token_expiration_and_reissue(self):
        email = "expire@demo.test"
        self.post("/register", name="Kodo testas", email=email, password="Bandymas123", role="player")
        query = "SELECT turinys FROM pranesimas WHERE gavejoElPastas=%s ORDER BY id DESC"
        old = scalar(query, email).splitlines()[-1]
        sql(
            "UPDATE patvirtinimo_zetonas SET galioja_iki=DATE_SUB(UTC_TIMESTAMP(),INTERVAL 1 SECOND) WHERE zaidejas=(SELECT id FROM zaidejas WHERE elPastas=%s)",
            email,
        )
        self.post("/confirm", 422, code=old)
        self.post("/resend", email=email)
        new = scalar(query, email).splitlines()[-1]
        self.assertNotEqual(old, new)
        self.post("/confirm", 422, code=old)
        self.post("/confirm", code=new)

    def test_mail_retry(self):
        sql(
            "INSERT INTO pranesimas(gavejoElPastas,tema,turinys) VALUES('smtp@steam.test','Testas','Laiškas')"
        )
        with patch("mailer.smtplib.SMTP", side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                deliver()
        self.assertGreater(scalar("SELECT COUNT(*) FROM pranesimas WHERE issiustas=0"), 0)
        with patch("mailer.smtplib.SMTP") as smtp:
            while deliver():
                pass
            self.assertTrue(smtp.return_value.__enter__.return_value.send_message.called)
        self.assertEqual(scalar("SELECT COUNT(*) FROM pranesimas WHERE issiustas=0"), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
