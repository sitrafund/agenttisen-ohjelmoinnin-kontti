#!/usr/bin/env python3
"""Portieerin tarkistin: Squidin ulkoinen apuohjelma.

Squid kirjoittaa jokaisesta uudesta kohteesta rivin, jossa on kohteen nimi
tai IP-osoite. Tarkistin vastaa OK (päästetään läpi) tai ERR (estetään).
Squid muistaa vastauksen hetken (squid.conf: ttl ja negative_ttl).

Säännöt ovat kahdessa tiedostossa: yleiset säännöt tiedostossa saannot.txt
ja projektin omat, puhelimella tehdyt päätökset tiedostossa
saannot-<projekti>.txt. Molempia käsitellään yhdessä:
  1. Jos jokin voimassa oleva estosääntö osuu kohteeseen, kohde estetään.
  2. Jos jokin voimassa oleva sallintasääntö osuu, kohde päästetään läpi.
  3. Muuten tehdään hyväksyntäpyyntö botille, ja kohde estetään toistaiseksi.

Jos Portieeri ei ole käytössä (PORTIEERI_KAYTOSSA ei ole 1), tarkistin päästää
kaiken läpi. Squidin oma IP-alueiden esto (alla) on silloinkin voimassa.

Estetyt IP-osoitteet ja -alueet valvoo lisäksi Squid itse. Se tarkistaa
osoitteen, johon yhteys todella avataan, mikä suojaa nimiltä, jotka osoittavat
tarkistimelle eri osoitteeseen kuin Squidille (DNS rebinding). Squidin lista
muodostetaan sääntötiedostoista: tarkistin.py --verkot <tiedosto>.

Sääntötiedostojen muoto on määritelty tiedostossa saannot.py.
"""

import ipaddress
import json
import os
import re
import socket
import sys
import time
from urllib.parse import unquote

from saannot import (KAYTOSSA, OMAT, PYYNNOT, VERKKOLISTA, YLEISET, Saannot, kelvollinen_kohde,
                     kirjoita_verkot, loki)


# --- Osoitteet ja pyynnöt --------------------------------------------------

def ip_osoite(teksti):
    try:
        ip = ipaddress.ip_address(teksti.split("%", 1)[0])
    except ValueError:
        return None
    # IPv6-muotoon kääritty IPv4-osoite (::ffff:192.168.1.1) ei saa ohittaa
    # estettyjä IPv4-alueita.
    if ip.version == 6 and ip.ipv4_mapped:
        return ip.ipv4_mapped
    return ip


def nimen_osoitteet(kohde):
    """Nimen kaikki IP-osoitteet. Tyhjä lista, jos nimeä ei löydy."""
    try:
        tiedot = socket.getaddrinfo(kohde, None)
    except (OSError, UnicodeError):
        return []
    return list({ip for ip in (ip_osoite(t[4][0]) for t in tiedot) if ip})


def pyyda(kohde):
    """Tekee botille hyväksyntäpyynnön. Palauttaa False, jos pyyntö on jo olemassa."""
    os.makedirs(PYYNNOT, exist_ok=True)
    nimi = re.sub(r"[^a-z0-9.:_-]", "_", kohde)
    polku = os.path.join(PYYNNOT, f"{nimi}.json")
    try:
        kahva = os.open(polku, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        return False
    with os.fdopen(kahva, "w", encoding="utf-8") as tiedosto:
        json.dump({"kohde": kohde, "aika": int(time.time())}, tiedosto)
    return True


# --- Squidin apuohjelma ----------------------------------------------------

saannot = Saannot([(YLEISET, True), (OMAT, False)])


def tarkista(kohde):
    """Palauttaa vastauksen ("OK" tai "ERR") ja syyn."""
    if not KAYTOSSA:
        return "OK", "Portieeri ei käytössä"

    suora_ip = ip_osoite(kohde)
    suorat = [suora_ip] if suora_ip else []

    # Ensin ilman nimenratkaisua: agentti valitsee nimen, ja DNS-kysely veisi
    # nimeen koodatun tiedon ulos ennen kuin kukaan on hyväksynyt kohdetta.
    paatos, saanto = saannot.tarkista(kohde, suorat, suorat)
    if paatos == "salli" and not suora_ip:
        # Sallitun nimen osoitteet tarkistetaan, jotta paikalliseen verkkoon
        # osoittava nimi ei pääse estettyjen osoitealueiden ohi.
        paatos, saanto = saannot.tarkista(kohde, [], nimen_osoitteet(kohde))
    if paatos == "esta":
        return "ERR", f"estetty ({saanto.tiedosto} rivi {saanto.rivi})"
    if paatos == "salli":
        return "OK", f"sallittu ({saanto.tiedosto} rivi {saanto.rivi})"
    if pyyda(kohde):
        loki(f"uusi hyväksyntäpyyntö: {kohde}")
    return "ERR", "odottaa hyväksyntää"


def kohde_rivilta(rivi):
    kohde = unquote(rivi.split()[0]).strip().lower().rstrip(".").strip("[]")
    if not kelvollinen_kohde(kohde):
        raise ValueError("kelvoton kohde")  # main vastaa ERR
    return kohde


def main():
    if sys.argv[1:2] == ["--verkot"]:
        kirjoita_verkot(sys.argv[2] if len(sys.argv) > 2 else VERKKOLISTA)
        return
    loki("tarkistin käynnistyi" + ("" if KAYTOSSA else " (Portieeri ei käytössä)"))
    for rivi in sys.stdin:
        if not rivi.strip():
            continue
        try:
            kohde = kohde_rivilta(rivi)
            vastaus, syy = tarkista(kohde)
        except Exception as virhe:  # Virhetilanteessa estetään varmuuden vuoksi.
            kohde, vastaus, syy = rivi.strip(), "ERR", "tarkistimen virhe"
            loki(f"virhe kohteessa {kohde}: {virhe}")
        if vastaus == "ERR":
            loki(f"{kohde}: {syy}")
        sys.stdout.write(f'{vastaus} message="{syy}"\n')
        sys.stdout.flush()


if __name__ == "__main__":
    main()