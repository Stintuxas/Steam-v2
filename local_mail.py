"""Loopback-only demonstration SMTP inbox; never forwards mail."""
from aiosmtpd.controller import Controller
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from email import policy
from email.parser import BytesParser
from pathlib import Path
from html import escape
import uuid

folder = Path('instance/mail')
folder.mkdir(parents=True, exist_ok=True)
class Inbox:
    async def handle_DATA(self, server, session, envelope):
        path = folder / (uuid.uuid4().hex + '.eml')
        temp = path.with_suffix('.tmp')
        temp.write_bytes(envelope.original_content)
        temp.replace(path)
        return '250 OK'
class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/':
            self.send_error(404); return
        parts = ['<!doctype html><meta charset="utf-8"><title>Steam 2.0 paštas</title><h1>Demonstracinė pašto dėžutė</h1><p><a href="/">Atnaujinti</a></p>']
        for path in sorted(folder.glob('*.eml'), key=lambda p:p.stat().st_mtime, reverse=True):
            msg = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
            body = msg.get_body(preferencelist=('plain',))
            parts.append('<hr><h2>'+escape(str(msg['Subject']))+'</h2><p>'+escape(str(msg['To']))+'</p><pre>'+escape(body.get_content() if body else '')+'</pre>')
        data = ''.join(parts).encode('utf-8')
        self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
if __name__ == '__main__':
    smtp = Controller(Inbox(), hostname='127.0.0.1', port=1025)
    smtp.start()
    try:
        ThreadingHTTPServer(('127.0.0.1',8025), Page).serve_forever()
    finally: smtp.stop()
