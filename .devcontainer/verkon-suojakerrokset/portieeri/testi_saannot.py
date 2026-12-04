"""Portieerin testit: python3 -B testi_saannot.py (ei kopioida imageen).

Testaa säännöt ja tarkistimen päätökset. Botti ja emojivahvistus tarvitsevat
Matrix-yhteyden, joten niitä ei testata tässä.
"""

import glob
import json
import os
import subprocess
import sys
import tempfile
import time

TAMA = os.path.dirname(os.path.abspath(__file__))
kansio = tempfile.mkdtemp()
os.environ.update(PORTIEERI_SAANTOKANSIO=kansio, PORTIEERI_DATA=kansio,
                  PORTIEERI_PROJEKTI="testi", PORTIEERI_KAYTOSSA="1")
sys.path.insert(0, TAMA)
import saannot as s  # noqa: E402

# Rivien tulkinta.
assert s.tulkitse_rivi("# kommentti", 1) is None
assert s.tulkitse_rivi("estä 10.0.0.0/8", 1).verkko is not None
assert s.tulkitse_rivi("SALLI Example.com.", 1).kohde == "example.com"
for virheellinen in ("salli", "ehkä x.fi", "salli x.fi huomenna"):
    try:
        s.tulkitse_rivi(virheellinen, 1)
        raise AssertionError(virheellinen)
    except ValueError:
        pass

# Esto voittaa sallinnan, ja .alue osuu myös alueeseen itseensä.
with open(s.YLEISET, "w", encoding="utf-8") as f:
    f.write("salli .example.com\nestä paha.example.com\nestä 10.0.0.0/8\n")
saannot = s.Saannot([(s.YLEISET, True), (s.OMAT, False)])
assert saannot.tarkista("example.com", [], [])[0] == "salli"
assert saannot.tarkista("api.example.com", [], [])[0] == "salli"
assert saannot.tarkista("paha.example.com", [], [])[0] == "esta"
assert saannot.tarkista("muu.fi", [], [])[0] is None

# Botin kirjoittamat säännöt: tallennus korvaa saman kohteen, poisto poistaa.
s.tallenna_saanto("uusi.fi", "salli")
s.tallenna_saanto("uusi.fi", "esta")
assert [(r.kohde, r.paatos) for r in s.omat_saannot()] == [("uusi.fi", "esta")]
assert s.poista_saanto("uusi.fi") and not s.poista_saanto("uusi.fi")

# Kohde, joka lisäisi sääntötiedostoon oman rivin, torjutaan.
for paha in ("paha.fi\nsalli .com", "paha.fi salli", "paha.fi#", "", ".com", ".paha.fi"):
    assert not s.kelvollinen_kohde(paha), paha
    try:
        s.tallenna_saanto(paha, "esta")
        raise AssertionError(paha)
    except ValueError:
        pass
assert s.kelvollinen_kohde("api.example.com") and s.kelvollinen_kohde("::ffff:10.0.0.1")

# Virheellinen rivi ohitetaan, muut säännöt toimivat ja rivinumerot pysyvät oikeina.
with open(s.YLEISET, "w", encoding="utf-8") as f:
    f.write("salli a.fi\nhöpö höpö\nestä b.fi\n")
assert [(r.kohde, r.rivi) for r in s.lue_saannot(s.YLEISET, hiljaa=True)] == [("a.fi", 1), ("b.fi", 3)]

# Voimassaoloaika: vanhentunut sääntö ei ole voimassa, ja tallennus siivoaa sen pois.
nyt = time.time()
assert not s.tulkitse_rivi("salli x.fi 2020-01-01 00:00", 1).voimassa_nyt(nyt)
assert s.tulkitse_rivi("salli x.fi 2999-01-01 00:00", 1).voimassa_nyt(nyt)
with open(s.OMAT, "w", encoding="utf-8") as f:
    f.write("# oma kommentti\nsalli vanha.fi 2020-01-01 00:00\n")
s.tallenna_saanto("uusi.fi", "salli", nyt + 3600)
with open(s.OMAT, encoding="utf-8") as f:
    sisalto = f.read()
assert "# oma kommentti" in sisalto and "vanha.fi" not in sisalto and "uusi.fi" in sisalto
s.poista_saanto("uusi.fi")

# Squidin estolista: vain voimassa olevat IP-estot molemmista tiedostoista.
with open(s.YLEISET, "w", encoding="utf-8") as f:
    f.write("estä 10.0.0.0/8\nestä 192.0.2.0/24 2020-01-01 00:00\nsalli 198.51.100.0/24\nestä nimi.fi\n")
s.tallenna_saanto("203.0.113.5", "esta")
lista = os.path.join(kansio, "verkot.txt")
assert s.kirjoita_verkot(lista)
with open(lista, encoding="utf-8") as f:
    assert f.read().splitlines()[1:] == ["10.0.0.0/8", "203.0.113.5/32"]
assert not s.kirjoita_verkot(lista)  # ei muutosta, Squidia ei tarvitse ladata uudelleen
s.poista_saanto("203.0.113.5")
with open(s.YLEISET, "w", encoding="utf-8") as f:
    f.write("salli a.fi\n")
assert s.kirjoita_verkot(lista)
with open(lista, encoding="utf-8") as f:
    assert f.read().splitlines()[1:] == ["0.0.0.0/32"]  # tyhjästä listasta Squid varoittaisi

# Repon yleisissä säännöissä ei ole virheellisiä rivejä, jotka ohitettaisiin hiljaa.
with open(os.path.join(TAMA, "..", "saannot", "saannot.txt"), encoding="utf-8") as f:
    for nro, rivi in enumerate(f, 1):
        s.tulkitse_rivi(rivi, nro)  # nostaa ValueErrorin virheellisestä rivistä


# Tarkistin kuten Squid sitä käyttää: rivit sisään, vastaukset ulos.
def tarkistin(*rivit):
    tulos = subprocess.run([sys.executable, "-B", os.path.join(TAMA, "tarkistin.py")],
                           input="".join(r + "\n" for r in rivit), capture_output=True,
                           text=True, env=os.environ, check=True)
    return [r.split()[0] for r in tulos.stdout.splitlines()]


with open(s.YLEISET, "w", encoding="utf-8") as f:
    f.write("salli .example.com\nestä paha.example.com\nestä 10.0.0.0/8\n"
            "salli localhost\nestä 127.0.0.0/8\nestä ::1/128\n")

assert tarkistin("example.com", "paha.example.com", "10.1.2.3", "[::ffff:10.0.0.1]",
                 "Example.COM.") == ["OK", "ERR", "ERR", "ERR", "OK"]

# Nimi, joka osoittaa estettyyn osoitteeseen, estetään, vaikka nimi olisi sallittu.
assert tarkistin("localhost") == ["ERR"]

# Tuntematon kohde: ERR ja yksi hyväksyntäpyyntö botille.
assert tarkistin("tuntematon.fi", "tuntematon.fi") == ["ERR", "ERR"]
pyynnot = glob.glob(os.path.join(s.PYYNNOT, "*.json"))
assert [json.load(open(p))["kohde"] for p in pyynnot] == ["tuntematon.fi"]

# URL-koodattu rivinvaihto ei saa päätyä pyynnöksi.
assert tarkistin("paha.fi%0asalli%20.com") == ["ERR"]
assert len(glob.glob(os.path.join(s.PYYNNOT, "*.json"))) == 1

# Nimeä ei ratkaista ennen kuin sallintasääntö osuu: DNS-kysely vuotaisi nimen ulos.
import tarkistin as t  # noqa: E402
ratkaistut = []
t.nimen_osoitteet = lambda kohde: ratkaistut.append(kohde) or []
assert t.tarkista("tuntematon.fi")[0] == "ERR"
assert t.tarkista("paha.example.com")[0] == "ERR"
assert ratkaistut == []
assert t.tarkista("api.example.com")[0] == "OK" and ratkaistut == ["api.example.com"]

# Pääkytkin pois: tarkistin päästää kaiken läpi, mutta Squidin estolistaan
# kirjoitetaan silti estetyt verkot (paikallinen verkko pysyy suojattuna).
os.environ["PORTIEERI_KAYTOSSA"] = "0"
assert tarkistin("paha.example.com") == ["OK"]
with open(s.YLEISET, "w", encoding="utf-8") as f:
    f.write("estä 192.168.0.0/16\n")
subprocess.run([sys.executable, "-B", os.path.join(TAMA, "tarkistin.py"), "--verkot", lista],
               check=True)
assert "192.168.0.0/16" in open(lista, encoding="utf-8").read()

print("ok")
