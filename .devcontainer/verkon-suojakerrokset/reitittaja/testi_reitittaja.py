"""Reitittäjän testit: python3 -B testi_reitittaja.py (ei kopioida imageen).

Tarkistaa asetusten luvun, salaisuuksien lisäämisen ja polkujen rajaukset
sekä välityksen päästä päähän paikallista testipalvelinta vasten.
"""

import base64
import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TAMA = os.path.dirname(os.path.abspath(__file__))
kansio = tempfile.mkdtemp()
os.environ["REITITTAJA_KANSIO"] = kansio
sys.path.insert(0, TAMA)
import reitittaja as r  # noqa: E402

# Oletusasetukset ovat kelvollisia ja käyttävät odotettuja salaisuuksia.
oletus = r.lue_rajapinnat(os.path.join(TAMA, "rajapinnat.toml"))
assert set(oletus) == {"mistral", "github", "github-api"}
assert r.viitteet(oletus["github"]) == ["GITHUB_TOKEN"]


def kirjoita(nimi, sisalto):
    polku = os.path.join(kansio, nimi)
    with open(polku, "w", encoding="utf-8") as f:
        f.write(sisalto)
    return polku


def virhe(tila, funktio, *args):
    try:
        funktio(*args)
    except r.Virhe as e:
        assert e.tila == tila, (e.tila, e)
        return str(e)
    raise AssertionError("ei virhettä")


# .env: kommentit, lainausmerkit ja tyhjät arvot.
env = kirjoita(".env", "# kommentti\nA=1\nB='kaksi'\nTYHJA=\n")
assert r.lue_salaisuudet(env) == {"A": "1", "B": "kaksi"}

# Kohteen on oltava https, paitsi omalla koneella.
for kohde in ("http://api.esimerkki.fi", "ftp://x.fi", "esimerkki.fi"):
    virhe(500, r.lue_rajapinnat, kirjoita("a.toml", f'[x]\nkohde = "{kohde}"\n'))
virhe(500, r.lue_rajapinnat, kirjoita("a.toml", '[X]\nkohde = "https://x.fi"\n'))
virhe(500, r.lue_rajapinnat, kirjoita("a.toml", '[x]\nkohde = "https://x.fi"\navain = 1\n'))
virhe(500, r.lue_rajapinnat, kirjoita("a.toml", "[x\n"))

rajapinnat = {
    "api": {"kohde": "https://api.esimerkki.fi/v1",
            "otsakkeet": {"X-Api-Key": "${AVAIN}"},
            "parametrit": {"key": "${AVAIN}"}},
    "git": {"kohde": "https://git.esimerkki.fi", "basic": "x:${TOKEN}",
            "polut": ["/oma/repo.git/*"]},
}
salaisuudet = {"AVAIN": "salainen", "TOKEN": "tok"}

# Agentin tunnisteet ja yhteysotsakkeet poistetaan, salaisuus lisätään.
kohde, polku, otsakkeet = r.valmistele(
    "POST", "/api/viestit?a=1",
    [("Authorization", "Bearer agentti"), ("x-api-key", "agentti"),
     ("Host", "reitittaja"), ("Anthropic-Beta", "jotain"), ("Expect", "100-continue")],
    rajapinnat, salaisuudet)
assert kohde.hostname == "api.esimerkki.fi"
assert polku == "/v1/viestit?a=1&key=salainen", polku
assert dict(otsakkeet) == {"Anthropic-Beta": "jotain", "Host": "api.esimerkki.fi",
                           "x-api-key": "salainen"}, otsakkeet

# Basic-tunnistus ja polkujen rajaus.
_, polku, otsakkeet = r.valmistele("GET", "/git/oma/repo.git/info/refs",
                                   [], rajapinnat, salaisuudet)
assert polku == "/oma/repo.git/info/refs"
assert dict(otsakkeet)["authorization"] == "Basic " + base64.b64encode(b"x:tok").decode()
virhe(403, r.valmistele, "GET", "/git/muu/repo.git/info/refs", [], rajapinnat, salaisuudet)
# Polun kiertäminen ei onnistu, ei myöskään koodattuna.
for paha in ("/git/oma/repo.git/../../muu/repo.git/x", "/git/oma/repo.git/%2e%2e/x",
             "/git/oma/repo.git//x", "/git/oma/repo.git/..%2fx"):
    virhe(400, r.valmistele, "GET", paha, [], rajapinnat, salaisuudet)

# Tuntematon rajapinta, puuttuva salaisuus ja välityspalvelinmuotoinen kutsu.
virhe(404, r.valmistele, "GET", "/muu/x", [], rajapinnat, salaisuudet)
viesti = virhe(502, r.valmistele, "GET", "/api/x", [], rajapinnat, {})
assert "AVAIN" in viesti and "salainen" not in viesti
virhe(400, r.valmistele, "GET", "http://paha.fi/api/x", [], rajapinnat, salaisuudet)

# Etusivu kertoo puuttuvat salaisuudet nimeltä mutta ei arvoja.
sivu = r.esittely(rajapinnat, {"AVAIN": "salainen"})
assert "PUUTTUU: TOKEN" in sivu and "salainen" not in sivu

# Polkujen rajaus ei päästä läpi etuliitteillä eikä koodatulla kauttaviivalla.
for ohi in ("/git/oma/repo.git-evil/x", "/git/oma/repo.gitx", "/git/oma%2Frepo.git/info"):
    virhe(403, r.valmistele, "GET", ohi, [], rajapinnat, salaisuudet)

# Tunnisteet poistetaan, vaikka otsakkeiden kirjoitustapa vaihtelee. Muut otsakkeet säilyvät.
_, _, otsakkeet = r.valmistele("GET", "/api/x",
                               [("PROXY-Authorization", "agentti"), ("Authorization", "agentti"),
                                ("X-API-KEY", "agentti"), ("Cookie", "a=b")],
                               rajapinnat, salaisuudet)
assert [v for k, v in otsakkeet if k.lower() == "x-api-key"] == ["salainen"], otsakkeet
assert not any(k.lower() in ("proxy-authorization", "authorization") for k, _ in otsakkeet)
assert ("Cookie", "a=b") in otsakkeet, otsakkeet


# --- Päästä päähän ----------------------------------------------------------
class Kohde(BaseHTTPRequestHandler):
    """Testipalvelin: palauttaa saamansa otsakkeet ja rungon JSONina."""
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        if self.headers.get("Transfer-Encoding") == "chunked":
            runko = b"".join(r._paloina(self.rfile))
        else:
            runko = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        data = json.dumps({"otsakkeet": dict(self.headers.items()), "polku": self.path,
                           "runko": runko.decode()}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/v1/ohjaus"):
            # Uudelleenohjaus toiseen osoitteeseen. Reitittäjä ei saa seurata sitä.
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{kaappausportti}/kaappaus")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/v1/hidas"):
            # Ei vastausta ennen kuin Reitittäjän aikaraja on ehtinyt päättyä.
            time.sleep(3)
            return
        # Suoratoisto: chunked-vastaus palasina.
        self.send_response(200)
        self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for pala in (b"data: 1\n\n", b"data: 2\n\n"):
            self.wfile.write(b"%x\r\n%s\r\n" % (len(pala), pala))
        self.wfile.write(b"0\r\n\r\n")

    def log_message(self, *args):
        pass


saadut = []  # Uudelleenohjauksen kohteeseen saapuneet Authorization-otsakkeet.


class Kaappaaja(BaseHTTPRequestHandler):
    """Uudelleenohjauksen kohde: kirjaa saapuneen pyynnön."""

    def do_GET(self):
        saadut.append(self.headers.get("Authorization"))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def palvelin(kasittelija):
    p = ThreadingHTTPServer(("127.0.0.1", 0), kasittelija)
    threading.Thread(target=p.serve_forever, daemon=True).start()
    return p.server_address[1]


kohdeportti = palvelin(Kohde)
kaappausportti = palvelin(Kaappaaja)
with socket.socket() as s:  # Portti, jossa ei kuuntele kukaan.
    s.bind(("127.0.0.1", 0))
    kiinni_portti = s.getsockname()[1]
perus = (f'[testi]\nkohde = "http://127.0.0.1:{kohdeportti}/v1"\n'
         'otsakkeet = { authorization = "Bearer ${T}" }\n'
         f'[kiinni]\nkohde = "http://127.0.0.1:{kiinni_portti}/v1"\n'
         'parametrit = { key = "${T}" }\n'
         f'[hidas]\nkohde = "http://127.0.0.1:{kohdeportti}/v1"\n')
kirjoita("rajapinnat.toml", perus)
kirjoita(".env", "T=salaisuus-x9\n")
reititinportti = palvelin(r.Kasittelija)


def kutsu(metodi, polku, runko=None, otsakkeet=None, chunked=False):
    c = http.client.HTTPConnection("127.0.0.1", reititinportti, timeout=10)
    c.request(metodi, polku, body=runko, headers=otsakkeet or {}, encode_chunked=chunked)
    v = c.getresponse()
    return v.status, v.read()


# Tavallinen runko: agentin tunniste vaihtuu oikeaan.
tila, data = kutsu("POST", "/testi/viesti", b"hei", {"Authorization": "Bearer agentti"})
vastaus = json.loads(data)
assert tila == 200 and vastaus["polku"] == "/v1/viesti" and vastaus["runko"] == "hei"
assert vastaus["otsakkeet"]["authorization"] == "Bearer salaisuus-x9", vastaus

# Chunked-runko (git push) välittyy ehjänä.
tila, data = kutsu("POST", "/testi/push", iter([b"osa1-", b"osa2"]), chunked=True)
assert json.loads(data)["runko"] == "osa1-osa2", data

# Suoratoistettu vastaus välittyy kokonaisena.
tila, data = kutsu("GET", "/testi/virta")
assert tila == 200 and data == b"data: 1\n\ndata: 2\n\n", data

# Etusivu ja virheet.
tila, data = kutsu("GET", "/")
assert tila == 200 and b"testi" in data and b"salaisuus-x9" not in data
assert kutsu("GET", "/muu/x")[0] == 404

# Uudelleenohjausta ei seurata: salaisuus ei lähde toiseen osoitteeseen.
tila, _ = kutsu("GET", "/testi/ohjaus")
assert tila == 302 and saadut == [], (tila, saadut)

# Kohde ei vastaa: virheessä ei ole salaisuutta.
tila, data = kutsu("GET", "/kiinni/x")
assert tila == 502 and b"salaisuus-x9" not in data, data

# Aikaraja: hidas kohde antaa 502:n eikä jää odottamaan.
r.AIKARAJA = 1
tila, data = kutsu("GET", "/hidas/hidas")
r.AIKARAJA = 600
assert tila == 502, (tila, data)

# Tiedostojen muutokset tulevat voimaan ilman uudelleenkäynnistystä.
kirjoita(".env", "T=uusi-arvo\n")
tila, data = kutsu("POST", "/testi/viesti", b"x")
assert json.loads(data)["otsakkeet"]["authorization"] == "Bearer uusi-arvo", data
kirjoita(".env", "T=salaisuus-x9\n")
kirjoita("rajapinnat.toml", perus + f'[uusi]\nkohde = "http://127.0.0.1:{kohdeportti}/v1"\n')
tila, data = kutsu("GET", "/uusi/virta")
assert tila == 200 and data == b"data: 1\n\ndata: 2\n\n", data

print("Reitittäjän testit OK")
