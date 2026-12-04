"""Portieerin säännöt: sääntötiedostojen muoto, lukeminen ja kirjoittaminen.

Säännöt ovat kahdessa tiedostossa: yleiset säännöt tiedostossa saannot.txt
ja projektin omat, puhelimella tehdyt päätökset tiedostossa
saannot-<projekti>.txt. Tarkistin lukee molemmat, botti kirjoittaa vain
projektin omaan tiedostoon. Näin sääntöjen muoto on määritelty vain yhdessä
paikassa.

Tiedostossa muodostetaan myös Squidin lista estetyistä IP-osoitteista ja
-alueista (kirjoita_verkot).
"""

import ipaddress
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SAANTOKANSIO = os.environ.get("PORTIEERI_SAANTOKANSIO", "/etc/portieeri")
PROJEKTI = os.environ.get("PORTIEERI_PROJEKTI", "projekti")
YLEISET = os.path.join(SAANTOKANSIO, "saannot.txt")
OMAT = os.path.join(SAANTOKANSIO, f"saannot-{PROJEKTI}.txt")
DATA = os.environ.get("PORTIEERI_DATA", "/var/lib/portieeri")
PYYNNOT = os.path.join(DATA, "pyynnot")
# Squidin lukema lista estetyistä IP-osoitteista ja -alueista.
VERKKOLISTA = os.path.join(DATA, "estetyt-verkot.txt")
KAYTOSSA = os.environ.get("PORTIEERI_KAYTOSSA") == "1"

# Projektin sääntötiedoston alku, kun botti luo tiedoston.
OTSIKKO = (
    f"# Projektin {PROJEKTI} omat säännöt. Portieeri lisää tähän puhelimella\n"
    "# tehdyt päätökset. Voit muokata tiedostoa myös itse. Muoto on sama kuin\n"
    "# tiedostossa saannot.txt.\n\n"
)
AIKAMUOTO = "%Y-%m-%d %H:%M"
PAATOKSET = {"salli": "salli", "estä": "esta", "esta": "esta"}

try:
    VYOHYKE = ZoneInfo(os.environ.get("TZ") or "Europe/Helsinki")
except (ZoneInfoNotFoundError, ValueError):
    VYOHYKE = timezone.utc


def loki(viesti):
    """Squid ohjaa apuohjelman virhetulosteen omaan lokiinsa."""
    print(f"portieeri: {viesti}", file=sys.stderr, flush=True)


def kelvollinen_kohde(kohde):
    """Kohde tulee agentilta. Välilyönti, rivinvaihto tai # lisäisi sääntötiedostoon oman rivin.
    Alkava piste tekisi kohteesta jokerisäännön (.com = kaikki *.com), joten sitä ei hyväksytä."""
    return re.fullmatch(r"[a-z0-9_:-][a-z0-9.:_-]*", kohde) is not None


@dataclass
class Saanto:
    paatos: str           # "salli" tai "esta"
    kohde: str            # kohde sellaisena kuin se on rivillä
    voimassa: float | None
    rivi: int
    tiedosto: str = ""
    verkko: object = None  # IP-osoitealue, jos kohde on osoite tai alue

    def voimassa_nyt(self, nyt):
        return self.voimassa is None or self.voimassa > nyt

    def osuu(self, kohde, osoitteet):
        """Osuuko sääntö kohteeseen nimen tai jonkin annetun IP-osoitteen perusteella."""
        if self.verkko is not None:
            return any(ip in self.verkko for ip in osoitteet)
        if self.kohde.startswith("."):
            return kohde == self.kohde[1:] or kohde.endswith(self.kohde)
        return kohde == self.kohde


def tulkitse_rivi(teksti, nro):
    """Palauttaa säännön tai None, jos rivi on tyhjä tai kommentti.

    Virheellisestä rivistä nostetaan ValueError.
    """
    sisalto = teksti.split("#", 1)[0].strip()
    if not sisalto:
        return None
    osat = sisalto.split()
    if len(osat) < 2:
        raise ValueError("kohde puuttuu")
    paatos = PAATOKSET.get(osat[0].lower())
    if not paatos:
        raise ValueError(f"tuntematon päätös {osat[0]!r}, käytä salli tai estä")
    kohde = osat[1].lower().rstrip(".")
    voimassa = None
    if len(osat) > 2:
        try:
            aika = datetime.strptime(" ".join(osat[2:]), AIKAMUOTO)
        except ValueError:
            raise ValueError("voimassaoloaika muotoa 2026-12-01 14:00") from None
        voimassa = aika.replace(tzinfo=VYOHYKE).timestamp()
    try:
        verkko = ipaddress.ip_network(kohde, strict=False)
    except ValueError:
        verkko = None
    return Saanto(paatos, kohde, voimassa, nro, verkko=verkko)


def lue_saannot(polku, pakollinen=True, hiljaa=False):
    """Kaikki tiedoston säännöt. Virheelliset rivit ohitetaan ja niistä ilmoitetaan."""
    nimi = os.path.basename(polku)
    saannot = []
    try:
        with open(polku, encoding="utf-8") as tiedosto:
            for nro, teksti in enumerate(tiedosto, 1):
                try:
                    saanto = tulkitse_rivi(teksti, nro)
                except ValueError as virhe:
                    if not hiljaa:
                        loki(f"{nimi} rivi {nro} ohitettu: {virhe}")
                    continue
                if saanto:
                    saanto.tiedosto = nimi
                    saannot.append(saanto)
    except FileNotFoundError:
        if pakollinen and not hiljaa:
            loki(f"sääntötiedostoa {polku} ei löydy")
    return saannot


def estetyt_verkot():
    """Voimassa olevat estetyt IP-osoitteet ja -alueet molemmista sääntötiedostoista."""
    # Myös kun Portieeri ei ole käytössä: paikallisen verkon esto ei ole valinnainen.
    nyt = time.time()
    return sorted({str(s.verkko) for polku in (YLEISET, OMAT)
                   for s in lue_saannot(polku, pakollinen=False, hiljaa=True)
                   if s.paatos == "esta" and s.verkko is not None and s.voimassa_nyt(nyt)})


def kirjoita_verkot(polku=VERKKOLISTA):
    """Kirjoittaa Squidin estolistan. Palauttaa True, jos lista muuttui."""
    verkot = estetyt_verkot()
    sisalto = "# Muodostettu sääntötiedostoista. Älä muokkaa, muutokset korvataan.\n"
    # Tyhjästä listasta Squid varoittaa. 0.0.0.0 on joka tapauksessa estetty.
    sisalto += "".join(f"{verkko}\n" for verkko in verkot) or "0.0.0.0/32\n"
    try:
        with open(polku, encoding="utf-8") as tiedosto:
            if tiedosto.read() == sisalto:
                return False
    except FileNotFoundError:
        pass
    _kirjoita(polku, [sisalto])
    return True


def omat_saannot(polku=OMAT):
    """Projektin omat voimassa olevat säännöt."""
    nyt = time.time()
    return [s for s in lue_saannot(polku, pakollinen=False) if s.voimassa_nyt(nyt)]


def loytyy(kohde, polku):
    """Onko tiedostossa sääntö täsmälleen tälle kohteelle."""
    return any(s.kohde == kohde for s in lue_saannot(polku, pakollinen=False))


def muotoile(paatos, kohde, voimassa=None):
    rivi = f"{'estä' if paatos == 'esta' else 'salli':<6} {kohde}"
    if voimassa:
        aika = datetime.fromtimestamp(voimassa, VYOHYKE).strftime(AIKAMUOTO)
        rivi = f"{rivi:<40} {aika}"
    return rivi + "\n"


def tallenna_saanto(kohde, paatos, voimassa=None, polku=OMAT):
    """Lisää päätöksen projektin sääntötiedoston loppuun.

    Saman kohteen vanhat säännöt ja kaikki vanhentuneet säännöt poistetaan.
    Kommentit ja muut rivit säilyvät ennallaan.
    """
    if not kelvollinen_kohde(kohde):
        raise ValueError(f"kelvoton kohde {kohde!r}")
    nyt = time.time()
    rivit = [r for r in _lue_rivit(polku) if not _poistettava(r, kohde, nyt)]
    if not rivit:
        rivit = [OTSIKKO]
    if not rivit[-1].endswith("\n"):
        rivit[-1] += "\n"
    rivit.append(muotoile(paatos, kohde, voimassa))
    _kirjoita(polku, rivit)


def poista_saanto(kohde, polku=OMAT):
    """Poistaa kohteen säännöt. Palauttaa True, jos jotain poistettiin."""
    rivit = _lue_rivit(polku)
    jaljelle = [r for r in rivit if not _poistettava(r, kohde, None)]
    if len(jaljelle) == len(rivit):
        return False
    _kirjoita(polku, jaljelle)
    return True


def _poistettava(rivi, kohde, nyt):
    """Onko rivi kohteen sääntö tai (jos nyt annetaan) vanhentunut sääntö."""
    try:
        saanto = tulkitse_rivi(rivi, 0)
    except ValueError:
        return False
    if not saanto:
        return False
    return saanto.kohde == kohde or (nyt is not None and not saanto.voimassa_nyt(nyt))


def _lue_rivit(polku):
    try:
        with open(polku, encoding="utf-8") as tiedosto:
            return tiedosto.readlines()
    except FileNotFoundError:
        return []


def _kirjoita(polku, rivit):
    """Kirjoittaa tiedoston kerralla ja säilyttää sen omistajan ja oikeudet.

    Näin käyttäjä voi edelleen muokata tiedostoa omalla koneellaan.
    """
    valiaikainen = polku + ".uusi"
    with open(valiaikainen, "w", encoding="utf-8") as tiedosto:
        tiedosto.writelines(rivit)
    try:
        malli = os.stat(polku) if os.path.exists(polku) else os.stat(os.path.dirname(polku))
        os.chown(valiaikainen, malli.st_uid, malli.st_gid)
        if os.path.exists(polku):
            os.chmod(valiaikainen, malli.st_mode & 0o7777)
    except OSError:
        pass
    os.replace(valiaikainen, polku)


class Saannot:
    """Sääntötiedostot muistissa. Tiedosto luetaan uudelleen, kun se muuttuu."""

    def __init__(self, polut):
        self.polut = polut
        self.muutettu = {}
        self.saannot = {}

    def paivita(self):
        for polku, pakollinen in self.polut:
            try:
                muutettu = os.stat(polku).st_mtime_ns
            except FileNotFoundError:
                muutettu = 0
            if muutettu == self.muutettu.get(polku):
                continue
            self.muutettu[polku] = muutettu
            self.saannot[polku] = lue_saannot(polku, pakollinen)
            sallinnat = sum(s.paatos == "salli" for s in self.saannot[polku])
            loki(f"luettu {os.path.basename(polku)}: {sallinnat} sallintaa, "
                 f"{len(self.saannot[polku]) - sallinnat} estoa")

    def tarkista(self, kohde, suorat, kaikki):
        """Palauttaa ("esta" tai "salli", sääntö) tai (None, None)."""
        self.paivita()
        nyt = time.time()
        voimassa = [s for saannot in self.saannot.values() for s in saannot
                    if s.voimassa_nyt(nyt)]
        for saanto in voimassa:
            if saanto.paatos == "esta" and saanto.osuu(kohde, kaikki):
                return "esta", saanto
        for saanto in voimassa:
            if saanto.paatos == "salli" and saanto.osuu(kohde, suorat):
                return "salli", saanto
        return None, None
