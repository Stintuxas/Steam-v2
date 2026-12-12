"""Local Windows launcher; owns only processes it starts."""
import os, sys, subprocess, time, secrets, json, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
STATE = ROOT / 'instance'
STATE.mkdir(exist_ok=True)
MYSQL = ROOT / 'mysql' / 'bin' / 'mysqld.exe'
DATA = STATE / 'mysql-data'
PORT = 3307

def main():
    if not MYSQL.is_file():
        raise RuntimeError('Išskleisk MySQL ZIP taip, kad būtų mysql/bin/mysqld.exe.')
    import pymysql
    from seed import seed
    config = STATE / 'local-db.json'
    if not config.exists():
        config.write_text(json.dumps({'root': secrets.token_hex(24), 'app': secrets.token_hex(24)}), encoding='utf-8')
    keys = json.loads(config.read_text(encoding='utf-8'))
    fresh = not DATA.exists()
    if fresh:
        subprocess.run([str(MYSQL), '--no-defaults', '--initialize-insecure', '--console', f'--basedir={MYSQL.parent.parent}', f'--datadir={DATA}'], check=True)
    log = (STATE / 'mysql.log').open('ab')
    processes = []
    def launch(args, **kw):
        p = subprocess.Popen(args, **kw); processes.append(p); return p
    def connect_root(password):
        return pymysql.connect(host='127.0.0.1', port=PORT, user='root', password=password, autocommit=True, connect_timeout=2)
    try:
        server = launch([str(MYSQL), '--no-defaults', '--console', f'--basedir={MYSQL.parent.parent}', f'--datadir={DATA}', f'--port={PORT}', '--bind-address=127.0.0.1', '--mysqlx=OFF'], stdout=log, stderr=log)
        for _ in range(90):
            if server.poll() is not None: raise RuntimeError('MySQL nepasileido; žr. instance/mysql.log')
            try:
                db = connect_root('' if fresh else keys['root']); break
            except pymysql.MySQLError: time.sleep(1)
        else: raise RuntimeError('MySQL neatsako; žr. instance/mysql.log')
        with db, db.cursor() as c:
            if fresh: c.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (keys['root'],))
            testing = '--test' in sys.argv
            name = 'steam2_test' if testing else 'steam2'
            if testing: c.execute('DROP DATABASE IF EXISTS steam2_test')
            c.execute(f'CREATE DATABASE IF NOT EXISTS {name} CHARACTER SET utf8mb4')
            c.execute("CREATE USER IF NOT EXISTS 'steam'@'127.0.0.1' IDENTIFIED BY %s", (keys['app'],))
            c.execute(f"GRANT ALL ON {name}.* TO 'steam'@'127.0.0.1'")
            if not testing:
                c.execute('USE steam2'); c.execute('SHOW TABLES')
                if not c.fetchall():
                    for stmt in (ROOT / 'schema.sql').read_text(encoding='utf-8').split(';'):
                        if stmt.strip(): c.execute(stmt)
        os.environ.update(DB_HOST='127.0.0.1', DB_PORT=str(PORT), DB_USER='steam', DB_PASSWORD=keys['app'], DB_NAME=name, DEMO_PASSWORD='Zaidejas2026!', SMTP_HOST='127.0.0.1', SMTP_PORT='1025')
        if testing:
            return subprocess.call([sys.executable, 'test_project.py'])
        seed()
        launch([sys.executable, 'local_mail.py'])
        launch([sys.executable, 'mailer.py'])
        web = launch([sys.executable, '-m', 'waitress', '--listen=127.0.0.1:8000', 'app:app'])
        print('Svetainė: http://localhost:8000 | Paštas: http://localhost:8025 | Stabdyti: Ctrl+C', flush=True)
        while all(p.poll() is None for p in processes): time.sleep(1)
        raise RuntimeError('Vienas iš procesų sustojo.')
    except KeyboardInterrupt:
        return 0
    finally:
        for p in reversed(processes[1:]):
            if p.poll() is None: p.terminate(); p.wait()
        if processes and processes[0].poll() is None:
            try:
                with connect_root(keys['root']) as db, db.cursor() as c: c.execute('SHUTDOWN')
                processes[0].wait(timeout=30)
            except Exception:
                print('MySQL tvarkingai sustabdyti nepavyko; žr. žurnalą.')
        log.close()

if __name__ == '__main__':
    sys.exit(main())
