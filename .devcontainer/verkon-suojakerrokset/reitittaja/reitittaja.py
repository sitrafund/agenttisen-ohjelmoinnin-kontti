"""Reitittäjä: välittää agentin API-kutsut ja lisää niihin salaisuudet.

Agentti kutsuu osoitetta http://reitittaja:8080/<nimi>/<polku>. Reitittäjä
etsii rajapinnan <nimi> tiedostosta rajapinnat.toml, poistaa kutsusta agentin
omat tunnisteet, lisää oikean salaisuuden ja välittää kutsun osoitteeseen
<kohde>/<polku>. Salaisuudet ovat tiedostossa .env muodossa NIMI=arvo.

Molemmat tiedostot luetaan jokaisella kutsulla, joten muutokset tulevat
voimaan heti ilman uudelleenkäynnistystä.

Osoite http://reitittaja:8080/ näyttää rajapinnat, puuttuvat salaisuudet ja
ohjeen uuden rajapinnan lisäämiseen. Salaisuuksien arvoja se ei näytä.
"""

import base64
import fnmatch
import http.client
import os
import re
import sys
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlencode, urlsplit

KANSIO = os.environ.get("REITITTAJA_KANSIO", "/etc/reitittaja")
RAJAPINNAT = os.path.join(KANSIO, "rajapinnat.toml")
SALAISUUDET = os.path.join(KANSIO, ".env")
PORTTI = int(os.environ.get("REITITTAJA_PORTTI", "8080"))
# Tekoälyn vastaukset voivat kestää minuutteja.
AIKARAJA = 600

VIITE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
NIMI = re.compile(r"[a-z0-9][a-z0-9-]*")
TUNNETUT = {"kohde", "otsakkeet", "parametrit", "basic", "polut"}
# Agentin omat tunnisteet poistetaan aina, jotta vain Reitittäjän salaisuus
# päätyy kutsuun.
TUNNISTEET = {"authorization", "x-api-key", "proxy-authorization"}
# Yhteyskohtaiset otsakkeet, joita ei välitetä eteenpäin.
YHTEYS = {"connection", "keep-alive", "te", "trailer", "transfer-encoding",
          "upgrade", "host", "expect", "content-length"}

OHJE = """\
Uuden rajapinnan lisääminen
---------------------------
Käyttäjä lisää rajapinnan tiedostoon reitittaja/rajapinnat.toml ja salaisuuden
tiedostoon reitittaja/.env isäntäkoneella. Agentti ei näe kumpaakaan
tiedostoa. Muutokset tulevat voimaan heti.

Malli tiedostoon rajapinnat.toml (salaisuus ei kuulu tähän, vaan viite ${NIMI}):

  [esimerkki]                          # kutsu: http://reitittaja:8080/esimerkki/...
  kohde = "https://api.esimerkki.fi"   # aina https
  otsakkeet = { authorization = "Bearer ${ESIMERKKI_API_KEY}" }
  # parametrit = { key = "${ESIMERKKI_API_KEY}" }   # avain kyselyparametrina
  # basic = "kayttaja:${ESIMERKKI_SALASANA}"         # HTTP Basic -tunnistus
  # polut = ["/v1/*"]                                 # vain nämä polut sallitaan

Rivi tiedostoon .env:

  ESIMERKKI_API_KEY=oikea-avain-tähän
"""


class Virhe(Exception):
    """Kutsu, jota Reitittäjä ei välitä. Viesti näytetään agentille."""

    def __init__(self, tila, viesti):
        super().__init__(viesti)
        self.tila = tila


def lue_salaisuudet(polku=SALAISUUDET):
    """Lukee .env-tiedoston: NIMI=arvo riveittäin, # aloittaa kommentin."""
    salaisuudet = {}
    try:
        with open(polku, encoding="utf-8") as f:
            for rivi in f:
                nimi, on, arvo = rivi.strip().partition("=")
                if on and not nimi.startswith("#"):
                    salaisuudet[nimi.strip()] = arvo.strip().strip("'\"")
    except FileNotFoundError:
        pass
    return {k: v for k, v in salaisuudet.items() if v}


def lue_rajapinnat(polku=RAJAPINNAT):
    """Lukee ja tarkistaa rajapinnat.toml-tiedoston."""
    try:
        with open(polku, "rb") as f:
            data = tomllib.load(f)
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as e:
        raise Virhe(500, f"Reitittäjä: virhe tiedostossa rajapinnat.toml: {e}")
    for nimi, r in data.items():
        if not isinstance(r, dict) or not NIMI.fullmatch(nimi):
            raise Virhe(500, f"Reitittäjä: rajapinnan nimi [{nimi}] ei kelpaa. "
                             "Käytä pieniä kirjaimia, numeroita ja viivaa.")
        if tuntematon := set(r) - TUNNETUT:
            raise Virhe(500, f"Reitittäjä: rajapinnassa [{nimi}] tuntemattomat "
                             f"kentät: {', '.join(sorted(tuntematon))}")
        kohde = urlsplit(str(r.get("kohde", "")))
        paikallinen = kohde.hostname in ("localhost", "127.0.0.1")
        # Salaisuus ei saa lähteä verkkoon salaamattomana.
        if not kohde.hostname or not (
                kohde.scheme == "https" or (kohde.scheme == "http" and paikallinen)):
            raise Virhe(500, f"Reitittäjä: rajapinnan [{nimi}] kohde ei ole "
                             "https-osoite.")
    return data


def viitteet(rajapinta):
    """Rajapinnan käyttämien salaisuuksien nimet."""
    arvot = [rajapinta.get("basic", "")]
    arvot += rajapinta.get("otsakkeet", {}).values()
    arvot += rajapinta.get("parametrit", {}).values()
    return sorted({n for a in arvot for n in VIITE.findall(str(a))})


def _sijoita(arvo, salaisuudet, nimi):
    def korvaa(m):
        if m[1] not in salaisuudet:
            raise Virhe(502, f"Reitittäjä: rajapinnan [{nimi}] salaisuus {m[1]} "
                             "puuttuu tiedostosta reitittaja/.env.")
        return salaisuudet[m[1]]
    return VIITE.sub(korvaa, str(arvo))


def turvallinen_polku(polku):
    """Torjuu polut, jotka voisivat kiertää polut-rajauksen."""
    purettu = unquote(polku)
    osat = purettu.split("/")
    return (purettu.startswith("/") and "\\" not in purettu
            and "//" not in purettu and ".." not in osat and "." not in osat)


def valmistele(metodi, osoite, otsakkeet, rajapinnat, salaisuudet):
    """Muodostaa välitettävän kutsun.

    Palauttaa (kohde, polku, otsakkeet): kohde on urlsplit-tulos, polku
    sisältää kyselyn ja otsakkeet ovat lista (nimi, arvo) -pareja.
    """
    osat = urlsplit(osoite)
    if osoite.startswith("/") is False or osat.netloc:
        raise Virhe(400, "Reitittäjä: kutsu osoitteeseen "
                         "http://reitittaja:8080/<rajapinta>/<polku>.")
    nimi, _, loput = osat.path.lstrip("/").partition("/")
    if nimi not in rajapinnat:
        raise Virhe(404, f"Reitittäjä: rajapintaa [{nimi}] ei ole. Katso "
                         "http://reitittaja:8080/")
    r = rajapinnat[nimi]
    polku = "/" + loput
    if not turvallinen_polku(polku):
        raise Virhe(400, "Reitittäjä: polku ei kelpaa.")
    if "polut" in r and not any(fnmatch.fnmatchcase(polku, p) for p in r["polut"]):
        raise Virhe(403, f"Reitittäjä: polku {polku} ei ole sallittu "
                         f"rajapinnassa [{nimi}].")

    kohde = urlsplit(r["kohde"])
    lisatyt = {k.lower(): _sijoita(v, salaisuudet, nimi)
               for k, v in r.get("otsakkeet", {}).items()}
    if "basic" in r:
        tunnus = _sijoita(r["basic"], salaisuudet, nimi).encode()
        lisatyt["authorization"] = "Basic " + base64.b64encode(tunnus).decode()
    pois = YHTEYS | TUNNISTEET | set(lisatyt)
    uudet = [(k, v) for k, v in otsakkeet if k.lower() not in pois]
    uudet += [("Host", kohde.netloc), *lisatyt.items()]

    kysely = osat.query
    if "parametrit" in r:
        lisa = urlencode({k: _sijoita(v, salaisuudet, nimi)
                          for k, v in r["parametrit"].items()})
        kysely = f"{kysely}&{lisa}" if kysely else lisa
    koko = kohde.path.rstrip("/") + quote(unquote(polku), safe="/@:+,;=-._~!$'()*")
    return kohde, koko + (f"?{kysely}" if kysely else ""), uudet


def esittely(rajapinnat, salaisuudet):
    """Etusivu agentille: rajapinnat, puuttuvat salaisuudet ja ohje."""
    rivit = ["Reitittäjä", "==========", "",
             "Kutsu: http://reitittaja:8080/<rajapinta>/<polku>", ""]
    for nimi, r in rajapinnat.items():
        puuttuu = [s for s in viitteet(r) if s not in salaisuudet]
        tila = f"PUUTTUU: {', '.join(puuttuu)}" if puuttuu else "valmis"
        rivit.append(f"  {nimi:<14} -> {r['kohde']:<34} {tila}")
    if not rajapinnat:
        rivit.append("  (ei rajapintoja)")
    return "\n".join(rivit) + "\n\n" + OHJE


def _paloina(rfile):
    """Purkaa chunked-muotoisen pyynnön rungon paloiksi (git lähettää näin)."""
    while True:
        koko = int(rfile.readline().split(b";")[0], 16)
        if koko == 0:
            while rfile.readline() not in (b"\r\n", b"\n", b""):
                pass
            return
        yield rfile.read(koko)
        rfile.readline()


def _lohkoina(rfile, pituus):
    while pituus > 0:
        pala = rfile.read(min(65536, pituus))
        if not pala:
            return
        pituus -= len(pala)
        yield pala


class Kasittelija(BaseHTTPRequestHandler):
    # HTTP/1.0: vastauksen loppu ilmaistaan sulkemalla yhteys, joten
    # suoratoistetut vastaukset voidaan välittää sellaisinaan.
    protocol_version = "HTTP/1.0"

    def _vastaa(self, tila, teksti):
        data = teksti.encode()
        self.send_response(tila)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _kasittele(self):
        try:
            rajapinnat = lue_rajapinnat()
            salaisuudet = lue_salaisuudet()
            if self.path in ("/", "") and self.command == "GET":
                return self._vastaa(200, esittely(rajapinnat, salaisuudet))
            kohde, polku, otsakkeet = valmistele(
                self.command, self.path, self.headers.items(),
                rajapinnat, salaisuudet)
        except Virhe as e:
            return self._vastaa(e.tila, str(e) + "\n")

        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            runko = _paloina(self.rfile)
        elif pituus := int(self.headers.get("Content-Length") or 0):
            runko = _lohkoina(self.rfile, pituus)
            otsakkeet.append(("Content-Length", str(pituus)))
        else:
            runko = None

        luokka = (http.client.HTTPSConnection if kohde.scheme == "https"
                  else http.client.HTTPConnection)
        yhteys = luokka(kohde.hostname, kohde.port, timeout=AIKARAJA)
        try:
            yhteys.putrequest(self.command, polku, skip_host=True,
                              skip_accept_encoding=True)
            for k, v in otsakkeet:
                yhteys.putheader(k, v)
            chunked = runko is not None and "Content-Length" not in dict(otsakkeet)
            if chunked:
                yhteys.putheader("Transfer-Encoding", "chunked")
            yhteys.endheaders()
            for pala in runko or ():
                yhteys.send(b"%x\r\n%s\r\n" % (len(pala), pala) if chunked else pala)
            if chunked:
                yhteys.send(b"0\r\n\r\n")
            vastaus = yhteys.getresponse()
        except (OSError, http.client.HTTPException) as e:
            yhteys.close()
            # Poikkeuksen teksti voi sisältää URL:n salaisuuksineen, joten agentille menee vain tyyppi.
            tyyppi = type(e).__name__
            print(f"reitittaja: yhteys {kohde.hostname} epäonnistui: {tyyppi}",
                  file=sys.stderr, flush=True)
            return self._vastaa(502, f"Reitittäjä: yhteys kohteeseen "
                                     f"{kohde.hostname} epäonnistui ({tyyppi}).\n")
        # Kyselyosaa ei kirjata, koska siinä voi olla salaisuus.
        print(f"reitittaja: {self.command} {self.path.split('?')[0]} "
              f"-> {vastaus.status}", file=sys.stderr, flush=True)
        try:
            self.send_response(vastaus.status, vastaus.reason)
            for k, v in vastaus.getheaders():
                if k.lower() not in YHTEYS - {"content-length"}:
                    self.send_header(k, v)
            self.end_headers()
            while pala := vastaus.read1(65536):
                self.wfile.write(pala)
                self.wfile.flush()
        except OSError:
            pass  # Agentti katkaisi yhteyden.
        finally:
            yhteys.close()

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _kasittele

    def log_message(self, muoto, *args):
        pass  # Oma loki yllä: oletusloki kirjaisi myös kyselyosan.


if __name__ == "__main__":
    print(f"reitittaja: kuuntelee porttia {PORTTI}, asetukset {KANSIO}",
          file=sys.stderr, flush=True)
    ThreadingHTTPServer(("", PORTTI), Kasittelija).serve_forever()
