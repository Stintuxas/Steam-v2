"""Deliver committed messages via SMTP. Failed attempts stay in the outbox."""

import logging
import os
import smtplib
import time
from email.message import EmailMessage
from core import connect


def deliver():
    with connect() as db, db.cursor() as c:
        c.execute("SELECT * FROM pranesimas WHERE issiustas=0 ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED")
        row = c.fetchone()
        if not row:
            return False
        msg = EmailMessage()
        msg["To"], msg["From"], msg["Subject"] = (
            row["gavejoElPastas"],
            os.getenv("MAIL_FROM", "platforma@steam.test"),
            row["tema"],
        )
        msg["Message-ID"] = f"<pranesimas-{row['id']}@steam.test>"
        msg.set_content(row["turinys"])
        with smtplib.SMTP(
            os.getenv("SMTP_HOST", "localhost"), int(os.getenv("SMTP_PORT", "1025")), timeout=8
        ) as smtp:
            if os.getenv("SMTP_TLS") == "1":
                smtp.starttls()
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(msg)
        c.execute(
            "UPDATE pranesimas SET issiustas=1,turinys=IF(tema=%s,'Patvirtinimo laiškas išsiųstas.',turinys) WHERE id=%s",
            ("Patvirtink savo Steam 2.0 paskyrą", row["id"]),
        )
        db.commit()
        return True


if __name__ == "__main__":
    while True:
        try:
            if not deliver():
                time.sleep(2)
        except Exception:
            logging.exception("Laiško išsiųsti nepavyko")
            time.sleep(10)
