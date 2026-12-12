-- MySQL 8.4 / InnoDB. Import into an empty UTF-8 database.
SET NAMES utf8mb4;

CREATE TABLE zaidejas (
 id INT PRIMARY KEY AUTO_INCREMENT,
 slapyvardis VARCHAR(80) NOT NULL UNIQUE,
 elPastas VARCHAR(254) NOT NULL UNIQUE,
 slaptazodis VARCHAR(255) NOT NULL,
 role ENUM('player','publisher','admin') NOT NULL DEFAULT 'player',
 registracijos_data DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 patvirtinimas BOOLEAN NOT NULL DEFAULT FALSE,
 demoLikutis DECIMAL(10,2) NOT NULL DEFAULT 100.00 CHECK(demoLikutis>=0),
 nesekmes INT NOT NULL DEFAULT 0,
 blokuota_iki DATETIME
) ENGINE=InnoDB;
CREATE TABLE zaidimo_leidejas (
 id INT PRIMARY KEY AUTO_INCREMENT,
 paskyra INT NOT NULL UNIQUE,
 pavadinimas VARCHAR(100) NOT NULL,
 FOREIGN KEY(paskyra) REFERENCES zaidejas(id)
);
CREATE TABLE patvirtinimo_zetonas (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidejas INT NOT NULL UNIQUE,
 kodas CHAR(64) NOT NULL UNIQUE, galioja_iki DATETIME NOT NULL, panaudotas BOOLEAN NOT NULL DEFAULT FALSE,
 FOREIGN KEY(zaidejas) REFERENCES zaidejas(id)
);
CREATE TABLE zaidimas (
 id INT PRIMARY KEY AUTO_INCREMENT, leidejas INT NOT NULL, pavadinimas VARCHAR(120) NOT NULL,
 aprasas TEXT NOT NULL, zanras VARCHAR(50) NOT NULL, kaina DECIMAL(10,2) NOT NULL CHECK(kaina>=0),
 kurejas VARCHAR(100) NOT NULL, isleidimoData DATE NOT NULL, amziausRiba INT NOT NULL CHECK(amziausRiba BETWEEN 0 AND 18),
 virselis INT NOT NULL DEFAULT 0, busena ENUM('pending','approved','rejected','removed') NOT NULL DEFAULT 'pending',
 paskelbtasPavadinimas VARCHAR(120) GENERATED ALWAYS AS (CASE WHEN busena='approved' THEN pavadinimas END) STORED UNIQUE,
 sprendimas VARCHAR(255), tikrino INT, sprendimo_data DATETIME,
 FOREIGN KEY(leidejas) REFERENCES zaidimo_leidejas(id), FOREIGN KEY(tikrino) REFERENCES zaidejas(id),
 UNIQUE(leidejas,pavadinimas)
);
CREATE TABLE sistemos_reikalavimai (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidimas INT NOT NULL, tipas ENUM('min','rec') NOT NULL,
 cpu INT NOT NULL CHECK(cpu BETWEEN 1 AND 5), gpu INT NOT NULL CHECK(gpu BETWEEN 1 AND 5),
 ramGB INT NOT NULL CHECK(ramGB>0), diskoGB INT NOT NULL CHECK(diskoGB>0), os VARCHAR(20) NOT NULL,
 UNIQUE(zaidimas,tipas), FOREIGN KEY(zaidimas) REFERENCES zaidimas(id)
);
CREATE TABLE irenginys (
 zaidejas INT PRIMARY KEY, cpu INT NOT NULL CHECK(cpu BETWEEN 1 AND 5), gpu INT NOT NULL CHECK(gpu BETWEEN 1 AND 5),
 ramGB INT NOT NULL CHECK(ramGB>0), diskoGB INT NOT NULL CHECK(diskoGB>0), os VARCHAR(20) NOT NULL,
 FOREIGN KEY(zaidejas) REFERENCES zaidejas(id)
);
CREATE TABLE krepselio_irasas (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidejas INT NOT NULL, zaidimas INT NOT NULL, pridetas DATETIME DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(zaidejas,zaidimas), FOREIGN KEY(zaidejas) REFERENCES zaidejas(id), FOREIGN KEY(zaidimas) REFERENCES zaidimas(id)
);
CREATE TABLE noru_saraso_irasas (
 prioritetas INT NOT NULL DEFAULT 3 CHECK(prioritetas BETWEEN 1 AND 5), norimaKaina DECIMAL(10,2) CHECK(norimaKaina>=0),
 id INT PRIMARY KEY AUTO_INCREMENT, zaidejas INT NOT NULL, zaidimas INT NOT NULL, pridetas DATETIME DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(zaidejas,zaidimas), FOREIGN KEY(zaidejas) REFERENCES zaidejas(id), FOREIGN KEY(zaidimas) REFERENCES zaidimas(id)
);
CREATE TABLE pirkimas (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidejas INT NOT NULL, pateiktas DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 bendraSuma DECIMAL(10,2) NOT NULL CHECK(bendraSuma>=0), valiuta CHAR(3) NOT NULL DEFAULT 'EUR',
 mokejimoBudas VARCHAR(30) NOT NULL DEFAULT 'Demo bankas', busena ENUM('paid','partial_refund','refunded') NOT NULL DEFAULT 'paid',
 FOREIGN KEY(zaidejas) REFERENCES zaidejas(id)
);
CREATE TABLE pirkimo_eilute (
 id INT PRIMARY KEY AUTO_INCREMENT, pirkimas INT NOT NULL, zaidimas INT NOT NULL, galutineKaina DECIMAL(10,2) NOT NULL CHECK(galutineKaina>=0),
 vienetoKaina DECIMAL(10,2) NOT NULL CHECK(vienetoKaina>=0), nuolaida DECIMAL(10,2) NOT NULL DEFAULT 0 CHECK(nuolaida>=0),
 CHECK(galutineKaina=vienetoKaina-nuolaida),
 licencijosRaktas CHAR(32) NOT NULL UNIQUE, aktyvuota BOOLEAN NOT NULL DEFAULT TRUE, UNIQUE(pirkimas,zaidimas),
 FOREIGN KEY(pirkimas) REFERENCES pirkimas(id), FOREIGN KEY(zaidimas) REFERENCES zaidimas(id)
);
CREATE TABLE bibliotekos_irasas (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidejas INT NOT NULL, zaidimas INT NOT NULL, eilute INT NOT NULL UNIQUE,
 pridetas DATETIME DEFAULT CURRENT_TIMESTAMP, zaistaSekundziu INT UNSIGNED NOT NULL DEFAULT 0, sesijosPradzia DATETIME,
 paskutiniKartaZaista DATETIME, idiegtas BOOLEAN NOT NULL DEFAULT FALSE,
 UNIQUE(zaidejas,zaidimas), FOREIGN KEY(zaidejas) REFERENCES zaidejas(id), FOREIGN KEY(zaidimas) REFERENCES zaidimas(id),
 FOREIGN KEY(eilute) REFERENCES pirkimo_eilute(id)
);
CREATE TABLE grupe (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidejas INT NOT NULL, pavadinimas VARCHAR(80) NOT NULL, UNIQUE(zaidejas,pavadinimas),
 FOREIGN KEY(zaidejas) REFERENCES zaidejas(id)
);
CREATE TABLE grupes_irasas (
 pridetas DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, pozicija INT UNSIGNED NOT NULL DEFAULT 0,
 pastaba VARCHAR(255), paryskintas BOOLEAN NOT NULL DEFAULT FALSE,
 grupe INT NOT NULL, biblioteka INT NOT NULL, PRIMARY KEY(grupe,biblioteka),
 FOREIGN KEY(grupe) REFERENCES grupe(id) ON DELETE CASCADE, FOREIGN KEY(biblioteka) REFERENCES bibliotekos_irasas(id) ON DELETE CASCADE
);
CREATE TABLE grazinimas (
 id INT PRIMARY KEY AUTO_INCREMENT, eilute INT NOT NULL,
 busena ENUM('approved','declined','failed') NOT NULL DEFAULT 'approved',
 ivykdytaEilute INT GENERATED ALWAYS AS (CASE WHEN busena='approved' THEN eilute END) STORED UNIQUE,
 komentaras VARCHAR(255), priezastis VARCHAR(255) NOT NULL,
 grazinamaSuma DECIMAL(10,2) NOT NULL CHECK(grazinamaSuma>=0), sprendimoData DATETIME DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(eilute) REFERENCES pirkimo_eilute(id)
);
CREATE TABLE forumas (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidejas INT NOT NULL, pavadinimas VARCHAR(120) NOT NULL, aprasymas TEXT NOT NULL,
 sukurtas DATETIME DEFAULT CURRENT_TIMESTAMP, uzrakintas BOOLEAN NOT NULL DEFAULT FALSE,
 FOREIGN KEY(zaidejas) REFERENCES zaidejas(id)
);
CREATE TABLE forumo_irasas (
 id INT PRIMARY KEY AUTO_INCREMENT, forumas INT NOT NULL, zaidejas INT NOT NULL, turinys TEXT NOT NULL,
 sukurtas DATETIME DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(forumas) REFERENCES forumas(id) ON DELETE CASCADE,
 FOREIGN KEY(zaidejas) REFERENCES zaidejas(id)
);
CREATE TABLE zaidimo_apzvalga (
 id INT PRIMARY KEY AUTO_INCREMENT, zaidimas INT NOT NULL, zaidejas INT NOT NULL, ivertinimas INT NOT NULL CHECK(ivertinimas BETWEEN 1 AND 5),
 komentaras VARCHAR(500) NOT NULL, sukurtas DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, atnaujinta DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(zaidimas,zaidejas),
 FOREIGN KEY(zaidimas) REFERENCES zaidimas(id), FOREIGN KEY(zaidejas) REFERENCES zaidejas(id)
);
CREATE TABLE pranesimas (
 id INT PRIMARY KEY AUTO_INCREMENT, gavejoElPastas VARCHAR(254) NOT NULL, tema VARCHAR(150) NOT NULL, turinys TEXT NOT NULL,
 pirkimas INT, grazinimas INT, issiustas BOOLEAN NOT NULL DEFAULT FALSE, israsymo_data DATETIME DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(pirkimas) REFERENCES pirkimas(id), FOREIGN KEY(grazinimas) REFERENCES grazinimas(id)
);
