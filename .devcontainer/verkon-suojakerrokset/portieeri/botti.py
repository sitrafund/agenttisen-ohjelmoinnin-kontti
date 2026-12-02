#!/usr/bin/env python3
"""Portieerin botti: salattu Matrix-yhteys puhelimeen.

Tarkistin tekee tuntemattomista kohteista hyväksyntäpyyntöjä kansioon
pyynnot/. Botti lähettää niistä kyselyn FluffyChatiin ja tallentaa
vastaukset projektin sääntötiedostoon saannot-<projekti>.txt. Yleisiin
sääntöihin (saannot.txt) botti ei kirjoita. Tiedostojen muoto on
määritelty tiedostossa saannot.py, jonka funktioita botti käyttää.

Botti luo itselleen ristiinvahvistusavaimet ja vastaa FluffyChatissa
aloitettuun emojivahvistukseen (vahvistus.py). Vahvistuksen jälkeen
FluffyChat ei enää varoita vahvistamattomasta laitteesta.

Kaikki viestit ovat päästä päähän salattuja. Botti luottaa omistajan
laitteisiin, jotka ovat käytössä botin ensimmäisellä käynnistyksellä.
Myöhemmin tilille kirjautuva laite on hyväksyttävä komennolla "luota".

Komennot (lähetä viestinä Portieeri-keskusteluun):
  säännöt          listaa projektin omat säännöt
  poista <kohde>   poistaa kohteen säännön projektin omista säännöistä
  luota <laite>    hyväksyy tilillesi kirjautuneen uuden laitteen
"""

import asyncio
import fcntl
import html
import json
import logging
import os
import re
import shutil
import sys
import time

from nio import (
    AsyncClient,
    AsyncClientConfig,
    InviteMemberEvent,
    MegolmEvent,
    RoomMessageText,
    RoomMessageUnknown,
    RoomSendError,
    SyncError,
    UnknownEvent,
)
from nio.exceptions import OlmUnverifiedDeviceError

from saannot import (DATA, OMAT, PROJEKTI, PYYNNOT, YLEISET, kelvollinen_kohde,
                     kirjoita_verkot, loytyy, omat_saannot, poista_saanto, tallenna_saanto)
from vahvistus import Ristiinvahvistus, Vahvistaja

AVAIMET = os.path.join(DATA, "avaimet")
KYSELYT = os.path.join(DATA, "kyselyt.json")
# Ristiinvahvistusavaimet säilyvät, vaikka botti saisi uuden laitteen.
RISTIINVAHVISTUS = os.path.join(DATA, "ristiinvahvistus.json")
LUKKO = os.path.join(DATA, "botti.lukko")

HS = os.environ["MATRIX_HOMESERVER"]
BOTTI_ID = os.environ["MATRIX_USER_ID"]
LAITE_ID = os.environ["MATRIX_DEVICE_ID"]
TUNNISTE = os.environ["MATRIX_ACCESS_TOKEN"]
HUONE = os.environ["MATRIX_ROOM_ID"]
OMISTAJA = os.environ["MATRIX_OWNER_ID"]

# Kyselyiden tapahtumatyypit. Sovellukset käyttävät vielä kokeellisia nimiä.
KYSELY = "org.matrix.msc3381.poll.start"
VASTAUS = "org.matrix.msc3381.poll.response"
LOPPU = "org.matrix.msc3381.poll.end"
TEKSTI = "org.matrix.msc1767.text"

# Vastausvaihtoehto: (painikkeen teksti, päätös, voimassaoloaika sekunteina)
VAIHTOEHDOT = {
    "24h": ("Salli 24h", "salli", 24 * 3600),
    "aina": ("Salli aina", "salli", None),
    "esta": ("Estä", "esta", None),
}

# Vastaamattomia kyselyitä puhelimessa korkeintaan kerrallaan.
AVOIMIA_KYSELYITA = 10

# Vanhempia komentoja ei suoriteta, jos ne tulevat vastaan käynnistyksen jälkeen.
KOMENNON_IKA = 5 * 60

# Jos viestiä ei saada auki tässä ajassa, käyttäjää pyydetään lähettämään se uudelleen.
PURKU_ODOTUS = 15

# Matrix-kirjaston rutiini-ilmoitukset pois kontin lokista.
logging.getLogger("nio").setLevel(logging.ERROR)


def loki(viesti):
    print(f"botti: {viesti}", flush=True)


def lue_json(polku, oletus):
    try:
        with open(polku, encoding="utf-8") as tiedosto:
            return json.load(tiedosto)
    except FileNotFoundError:
        return oletus
    except ValueError as virhe:
        loki(f"tiedostoa {polku} ei voitu lukea: {virhe}")
        return oletus


def kirjoita_json(polku, data):
    """Kirjoittaa tiedoston kerralla, jotta tarkistin ei näe puolikasta tiedostoa."""
    valiaikainen = polku + ".uusi"
    with open(valiaikainen, "w", encoding="utf-8") as tiedosto:
        json.dump(data, tiedosto, ensure_ascii=False, indent=2)
    os.replace(valiaikainen, polku)


def poista_pyynto(kohde):
    for nimi in os.listdir(PYYNNOT):
        polku = os.path.join(PYYNNOT, nimi)
        if lue_json(polku, {}).get("kohde") == kohde:
            os.remove(polku)


def lukitse():
    """Vain yksi botti kerrallaan voi käyttää projektin avainvarastoa."""
    kahva = open(LUKKO, "w")
    try:
        fcntl.flock(kahva, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        loki("Toinen botti käyttää jo tämän projektin avainvarastoa. "
             "Odotetaan, että se sulkeutuu.")
        fcntl.flock(kahva, fcntl.LOCK_EX)
        loki("Toinen botti sulkeutui. Jatketaan.")
    return kahva


def valmistele_avaimet():
    """Tyhjentää avainvaraston, jos alusta.sh on luonut botille uuden laitteen.

    Palauttaa True, jos varasto on uusi.
    """
    merkki = os.path.join(AVAIMET, "laite.txt")
    try:
        with open(merkki, encoding="utf-8") as tiedosto:
            vanha = tiedosto.read().strip()
    except FileNotFoundError:
        vanha = None
    if vanha == LAITE_ID:
        return False
    if vanha:
        loki("Botin laite on vaihtunut. Vanha avainvarasto tyhjennetään.")
    shutil.rmtree(AVAIMET, ignore_errors=True)
    os.makedirs(AVAIMET)
    with open(merkki, "w", encoding="utf-8") as tiedosto:
        tiedosto.write(LAITE_ID)
    kirjoita_json(KYSELYT, {})
    return True


def html_muotoilu(teksti):
    """Muuntaa viestin kevyen merkintätavan HTML:ksi, jonka FluffyChat näyttää muotoiltuna.

    **lihavointi**, `koodi`, linkit, "- "-luettelot ja "1. "-numeroidut luettelot.
    Tyhjä rivi erottaa kappaleet.
    """
    def rivi(r):
        r = html.escape(r)
        r = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", r)
        r = re.sub(r"`(.+?)`", r"<code>\1</code>", r)
        return re.sub(r"(https?://[^\s<]+)", r'<a href="\1">\1</a>', r)

    lohkot = []
    for kappale in teksti.split("\n\n"):
        rivit = kappale.split("\n")
        if all(r.startswith("- ") for r in rivit):
            lohkot.append("<ul>" + "".join(f"<li>{rivi(r[2:])}</li>" for r in rivit) + "</ul>")
        elif all(re.match(r"\d+\. ", r) for r in rivit):
            lohkot.append("<ol>" + "".join(
                f"<li>{rivi(r.split('. ', 1)[1])}</li>" for r in rivit) + "</ol>")
        else:
            lohkot.append("<p>" + "<br>".join(rivi(r) for r in rivit) + "</p>")
    return "".join(lohkot)


def kesto_tekstina(sekunnit):
    tunnit = int(sekunnit // 3600)
    if tunnit >= 1:
        return f"{tunnit} h"
    return f"{max(1, int(sekunnit // 60))} min"


class Botti:
    def __init__(self, uusi_varasto):
        asetukset = AsyncClientConfig(store_sync_tokens=True, encryption_enabled=True)
        self.client = AsyncClient(HS, BOTTI_ID, device_id=LAITE_ID,
                                  store_path=AVAIMET, config=asetukset)
        self.client.restore_login(BOTTI_ID, LAITE_ID, TUNNISTE)
        self.uusi_varasto = uusi_varasto
        self.kyselyt = lue_json(KYSELYT, {})  # kyselyn tapahtumatunnus -> kohde
        # Viestit, joiden avainta ei vielä ole: tunnus -> [viesti, saapumisaika, ilmoitettu]
        self.purkamattomat = {}
        # Sääntötiedostojen muutosajat ja Squidin estolistan viimeisin tarkistus.
        self.saantojen_ajat = None
        self.verkot_tarkistettu = 0
        self.ristiinvahvistus = Ristiinvahvistus(self.client, BOTTI_ID, LAITE_ID,
                                                 RISTIINVAHVISTUS, loki)
        self.vahvistaja = Vahvistaja(self, BOTTI_ID, LAITE_ID, OMISTAJA,
                                     self.ristiinvahvistus, loki)

    # --- Luottamus ----------------------------------------------------------

    def paivita_luottamus(self):
        """Luottaa omistajan laitteisiin, kun luotettuja laitteita ei vielä ole.

        Myöhemmin ilmestyvät laitteet estetään. Palauttaa uudet estetyt
        omistajan laitteet, jotta niistä voidaan ilmoittaa.
        """
        uudet = []
        # Niin kauan kuin yhteenkään omistajan laitteeseen ei luoteta, luotetaan
        # kaikkiin. Näin myös myöhemmin liittyvän omistajan laitteet hyväksytään.
        omistajan_laitteet = list(self.client.device_store.active_user_devices(OMISTAJA))
        alkuluottamus = not any(laite.verified for laite in omistajan_laitteet)
        for kayttaja in (OMISTAJA, BOTTI_ID):
            for laite in self.client.device_store.active_user_devices(kayttaja):
                if laite.id == LAITE_ID or laite.verified or laite.blacklisted:
                    continue
                if kayttaja == OMISTAJA and alkuluottamus:
                    self.client.verify_device(laite)
                    loki(f"luotetaan laitteeseen {laite.id}")
                else:
                    self.client.blacklist_device(laite)
                    loki(f"uusi laite estetty: {kayttaja} {laite.id}")
                    if kayttaja == OMISTAJA:
                        uudet.append(laite)
        return uudet

    # --- Lähettäminen -------------------------------------------------------

    async def laheta(self, tyyppi, sisalto, huone=HUONE):
        """Lähettää salatun viestin. Palauttaa tapahtumatunnuksen tai None."""
        for _ in range(3):
            if self.client.should_query_keys:
                await self.client.keys_query()
            self.paivita_luottamus()
            try:
                vastaus = await self.client.room_send(huone, tyyppi, sisalto)
            except OlmUnverifiedDeviceError:
                continue
            if isinstance(vastaus, RoomSendError):
                loki(f"viestiä ei voitu lähettää: {vastaus.message}")
                return None
            return vastaus.event_id
        loki("viestiä ei voitu lähettää: laitteiden luottamus ei ratkennut")
        return None

    async def laheta_teksti(self, teksti, huone=HUONE):
        """Lähettää muotoillun viestin. Pelkkä teksti on mukana ilmoituksia varten."""
        return await self.laheta("m.room.message", {
            "msgtype": "m.text",
            "body": teksti.replace("**", "").replace("`", ""),
            "format": "org.matrix.custom.html",
            "formatted_body": html_muotoilu(teksti),
        }, huone)

    async def laheta_kysely(self, kohde):
        # FluffyChat näyttää kyselyn kysymyksen pelkkänä tekstinä, joten lihavointia
        # ei voi käyttää. Kohde erotetaan omaksi kappaleekseen.
        kysymys = f"Agentin kontista ({PROJEKTI}) yritetään ottaa yhteyttä:\n\n{kohde}"
        vaihtoehdot = [{"id": tunnus, TEKSTI: nimi} for tunnus, (nimi, _, _) in VAIHTOEHDOT.items()]
        varateksti = kysymys + "".join(
            f"\n{i}. {nimi}" for i, (nimi, _, _) in enumerate(VAIHTOEHDOT.values(), 1))
        return await self.laheta(KYSELY, {
            KYSELY: {
                "question": {TEKSTI: kysymys},
                "kind": "org.matrix.msc3381.poll.disclosed",
                "max_selections": 1,
                "answers": vaihtoehdot,
            },
            TEKSTI: varateksti,
        })

    # --- Saapuvat tapahtumat ------------------------------------------------

    async def tapahtuma(self, huone, tapahtuma):
        if tapahtuma.sender != OMISTAJA:
            return
        # Emojivahvistus voi tapahtua myös muussa omistajan kanssa jaetussa keskustelussa.
        if Vahvistaja.koskee(tapahtuma):
            await self.vahvistaja.kasittele(huone.room_id, tapahtuma)
            return
        if huone.room_id != HUONE:
            return
        if isinstance(tapahtuma, MegolmEvent):
            await self.purkamaton(huone, tapahtuma)
            return
        # Vain salattu viesti luotetulta laitteelta kelpaa.
        if not (tapahtuma.decrypted and tapahtuma.verified):
            loki("ohitettiin viesti, joka ei tullut luotetulta laitteelta")
            return
        if isinstance(tapahtuma, RoomMessageText):
            ika = time.time() - tapahtuma.server_timestamp / 1000
            if ika <= KOMENNON_IKA:
                await self.komento(tapahtuma.body.strip())
        elif isinstance(tapahtuma, UnknownEvent) and tapahtuma.type == VASTAUS:
            await self.kasittele_vastaus(tapahtuma.source.get("content", {}))

    async def purkamaton(self, huone, tapahtuma):
        """Viesti, jonka avain puuttuu. Avainta pyydetään, ja purkua yritetään uudelleen."""
        if tapahtuma.event_id in self.purkamattomat:
            return
        loki("omistajan viestiä ei voitu purkaa, pyydetään avainta")
        tapahtuma.room_id = huone.room_id
        self.purkamattomat[tapahtuma.event_id] = [tapahtuma, time.time(), False]
        try:
            await self.client.request_room_key(tapahtuma)
        except Exception as virhe:  # Avainpyyntö on vain apukeino.
            loki(f"avainpyyntö epäonnistui: {virhe}")

    async def kasittele_purkamattomat(self):
        """Yrittää purkaa odottavat viestit.

        Käyttäjälle ilmoitetaan kerran jokaisesta viestistä, jota ei saada auki.
        Samaan aikaan lukematta jääneistä viesteistä lähetetään yksi yhteinen ilmoitus.
        """
        nyt = time.time()
        ilmoitettavia = False
        for tunnus, tieto in list(self.purkamattomat.items()):
            tapahtuma, saapui, ilmoitettu = tieto
            try:
                purettu = self.client.decrypt_event(tapahtuma)
            except Exception:
                purettu = None
            if getattr(purettu, "decrypted", False):
                del self.purkamattomat[tunnus]
                loki("puuttuva avain saapui, viesti purettu")
                await self.tapahtuma(self.client.rooms[HUONE], purettu)
                continue
            if not ilmoitettu and nyt - saapui > PURKU_ODOTUS:
                tieto[2] = True
                ilmoitettavia = True
            if nyt - saapui > 600:
                del self.purkamattomat[tunnus]
        if ilmoitettavia:
            await self.laheta_teksti(
                "⚠️ **En saanut viimeisintä viestiäsi auki.** Puhelimesi ei ehtinyt saada "
                "Portieerin salausavaimia. Lähetä viesti tai vastaa kyselyyn uudelleen.")

    async def kasittele_vastaus(self, sisalto):
        kysely_id = sisalto.get("m.relates_to", {}).get("event_id")
        kohde = self.kyselyt.get(kysely_id)
        if not kohde:
            return
        valinnat = sisalto.get(VASTAUS, {}).get("answers") or []
        if not valinnat or valinnat[0] not in VAIHTOEHDOT:
            return
        nimi, paatos, kesto = VAIHTOEHDOT[valinnat[0]]
        tallenna_saanto(kohde, paatos, time.time() + kesto if kesto else None)
        poista_pyynto(kohde)
        del self.kyselyt[kysely_id]
        kirjoita_json(KYSELYT, self.kyselyt)
        loki(f"{kohde}: {nimi}")

        await self.laheta(LOPPU, {
            LOPPU: {},
            TEKSTI: f"Kysely suljettu: {nimi}",
            "m.relates_to": {"rel_type": "m.reference", "event_id": kysely_id},
        })
        if paatos == "esta":
            kuittaus = f"🚫 **{kohde}** estetty. Voit poistaa eston viestillä `poista {kohde}`."
        elif kesto:
            kuittaus = f"✅ **{kohde}** sallittu {kesto // 3600} tunniksi."
        else:
            kuittaus = f"✅ **{kohde}** sallittu pysyvästi."
        await self.laheta_teksti(kuittaus)

    async def komento(self, teksti):
        osat = teksti.split()
        sana = osat[0].lower() if osat else ""
        if sana in ("säännöt", "saannot"):
            await self.laheta_teksti(self.saannot_tekstina())
        elif sana == "poista" and len(osat) == 2:
            kohde = osat[1].lower()
            if poista_saanto(kohde):
                await self.laheta_teksti(
                    f"🗑️ **{kohde}**: sääntö poistettu. Seuraavasta yrityksestä tulee uusi kysely.")
            elif loytyy(kohde, YLEISET):
                await self.laheta_teksti(
                    f"ℹ️ **{kohde}** on yleisissä säännöissä. Muuta sitä tiedostossa `saannot.txt`.")
            else:
                await self.laheta_teksti(f"Kohteelle **{kohde}** ei ole sääntöä.")
        elif sana == "luota" and len(osat) == 2:
            await self.luota(osat[1])
        else:
            await self.laheta_teksti(
                "**Komennot**\n\n"
                "- `säännöt` – listaa projektin omat säännöt\n"
                "- `poista <kohde>` – poistaa kohteen säännön\n"
                "- `luota <laite>` – hyväksyy tilillesi kirjautuneen uuden laitteen\n\n"
                "Voit myös vahvistaa Portieerin emojeilla, jos sovelluksesi tarjoaa "
                "Portieerin profiilissa Vahvista-vaihtoehdon.")

    def saannot_tekstina(self):
        saannot = omat_saannot()
        tiedosto = os.path.basename(OMAT)
        if not saannot:
            return ("Projektilla ei ole vielä omia sääntöjä. "
                    "Yleiset säännöt ovat tiedostossa `saannot.txt`.")
        rivit = []
        for saanto in sorted(saannot, key=lambda s: s.kohde):
            if saanto.paatos == "esta":
                rivit.append(f"- 🚫 `{saanto.kohde}` estetty")
            elif saanto.voimassa:
                jaljella = kesto_tekstina(saanto.voimassa - time.time())
                rivit.append(f"- ✅ `{saanto.kohde}` sallittu, voimassa vielä {jaljella}")
            else:
                rivit.append(f"- ✅ `{saanto.kohde}` sallittu pysyvästi")
        return (f"**Projektin omat säännöt** (`{tiedosto}`)\n\n" + "\n".join(rivit)
                + "\n\nYleiset säännöt ovat tiedostossa `saannot.txt`.")

    async def luota(self, laite_id):
        for laite in self.client.device_store.active_user_devices(OMISTAJA):
            if laite.id == laite_id:
                self.client.unblacklist_device(laite)
                self.client.verify_device(laite)
                loki(f"luotetaan laitteeseen {laite_id}")
                await self.laheta_teksti(f"✅ Laitteeseen `{laite_id}` luotetaan nyt.")
                return
        await self.laheta_teksti(f"Tililläsi ei ole laitetta `{laite_id}`.")

    # --- Pyyntöjen seuranta -------------------------------------------------

    async def paivita_verkkoestot(self):
        """Päivittää Squidin estolistan, kun sääntötiedostot muuttuvat.

        Lista tarkistetaan myös minuutin välein, jotta määräaikaiset estot vanhenevat.
        """
        ajat = tuple(os.stat(p).st_mtime_ns if os.path.exists(p) else 0 for p in (YLEISET, OMAT))
        if ajat == self.saantojen_ajat and time.time() - self.verkot_tarkistettu < 60:
            return
        self.saantojen_ajat = ajat
        self.verkot_tarkistettu = time.time()
        if kirjoita_verkot():
            loki("verkkoestot muuttuivat, Squid lukee ne uudelleen")
            prosessi = await asyncio.create_subprocess_exec(
                "squid", "-k", "reconfigure",
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            await prosessi.wait()

    async def seuraa_pyyntoja(self):
        while True:
            await self.paivita_verkkoestot()
            await self.kasittele_purkamattomat()
            for laite in self.paivita_luottamus():
                nimi = laite.display_name or "nimetön"
                await self.laheta_teksti(
                    f"⚠️ **Tilillesi on kirjautunut uusi laite:** {nimi} (`{laite.id}`)\n\n"
                    "Portieeri ei lähetä sille viestejä eikä hyväksy sen vastauksia. "
                    "Jos laite on sinun, lähetä tältä laitteelta:\n"
                    f"`luota {laite.id}`")
            kysytyt = set(self.kyselyt.values())
            for nimi in sorted(os.listdir(PYYNNOT)):
                # Kaapattu agentti ei saa hukuttaa puhelinta kyselyihin. Loput odottavat vuoroaan.
                if len(self.kyselyt) >= AVOIMIA_KYSELYITA:
                    break
                kohde = lue_json(os.path.join(PYYNNOT, nimi), {}).get("kohde")
                if not kohde or kohde in kysytyt or not kelvollinen_kohde(kohde):
                    continue
                kysely_id = await self.laheta_kysely(kohde)
                if kysely_id:
                    self.kyselyt[kysely_id] = kohde
                    kirjoita_json(KYSELYT, self.kyselyt)
                    kysytyt.add(kohde)
                    loki(f"kysely lähetetty: {kohde}")
            await asyncio.sleep(2)

    # --- Käynnistys ---------------------------------------------------------

    async def kutsu(self, huone, tapahtuma):
        """Liitytään omistajan kutsumaan keskusteluun, esimerkiksi vahvistusta varten."""
        if (tapahtuma.sender == OMISTAJA and tapahtuma.state_key == BOTTI_ID
                and tapahtuma.membership == "invite"):
            await self.client.join(huone.room_id)

    async def aja(self):
        ensimmainen = self.uusi_varasto
        if self.client.should_upload_keys:
            await self.client.keys_upload()
        tapahtumat = (RoomMessageText, RoomMessageUnknown, UnknownEvent, MegolmEvent)
        self.client.add_event_callback(self.kutsu, InviteMemberEvent)
        # Ensimmäisellä käynnistyksellä vanhoja tapahtumia ei käsitellä.
        if not self.uusi_varasto:
            self.client.add_event_callback(self.tapahtuma, tapahtumat)
        vastaus = await self.client.sync(timeout=0, full_state=True)
        if isinstance(vastaus, SyncError):
            raise RuntimeError(f"Matrix-yhteys epäonnistui: {vastaus.message}")
        if self.client.should_query_keys:
            await self.client.keys_query()
        self.paivita_luottamus()
        if self.uusi_varasto:
            self.client.add_event_callback(self.tapahtuma, tapahtumat)
            self.uusi_varasto = False
        tehtavat = [self.client.sync_forever(timeout=30000, full_state=True), self.seuraa_pyyntoja()]
        ongelma = await self.ristiinvahvistus.varmista()
        if ongelma and ongelma.uudelleen:
            loki(f"ristiinvahvistus odottaa nollausta: {ongelma.teksti}")
            await self.pyyda_nollausta(ongelma.url)
            tehtavat.append(self.odota_nollausta())
        else:
            if ongelma:
                loki(f"ristiinvahvistus: {ongelma.teksti}")
                await self.laheta_teksti(
                    f"⚠️ **Ristiinvahvistus ei ole käytössä.** {ongelma.teksti}\n\n"
                    "Portieeri toimii silti, mutta sovelluksesi voi varoittaa "
                    "vahvistamattomasta laitteesta.")
            if ensimmainen:
                await self.kaikki_valmista()
            else:
                await self.laheta_teksti("✅ Portieeri on taas käynnissä.")
        loki("käynnissä")
        await asyncio.gather(*tehtavat)

    async def kaikki_valmista(self):
        await self.laheta_teksti(
            "✅ **Kaikki valmista!**\n\n"
            f"Portieeri valvoo nyt projektin `{PROJEKTI}` verkkoyhteyksiä. Kun agentin "
            "kontista yritetään ottaa yhteyttä uuteen osoitteeseen, kysyn sinulta täällä "
            "lupaa.\n\n"
            "Kirjoita **apua**, niin näet komennot.")

    async def pyyda_nollausta(self, url):
        tunnus = BOTTI_ID.split(":", 1)[0].lstrip("@")
        await self.laheta_teksti(
            "🔑 **Vielä yksi vaihe**\n\n"
            "Portieerin tilillä on salausavaimet, jotka luotiin tilin luonnin yhteydessä. "
            "Ne pitää nollata, jotta sovelluksesi voi luottaa Portieeriin.\n\n"
            f"1. Avaa linkki: {url}\n"
            f"2. Kirjaudu Portieerin tunnuksella **{tunnus}**, älä omallasi.\n"
            "3. Hyväksy digitaalisen identiteetin nollaus. Se koskee vain Portieeria.\n\n"
            "Jatkan automaattisesti, kun nollaus on tehty.")

    async def odota_nollausta(self):
        """Yrittää ristiinvahvistusta uudelleen, kunnes botin identiteetti on nollattu."""
        for _ in range(60):  # 30 minuuttia
            await asyncio.sleep(30)
            ongelma = await self.ristiinvahvistus.varmista()
            if not ongelma:
                loki("ristiinvahvistus otettu käyttöön")
                await self.laheta_teksti("✅ Nollaus onnistui.")
                await self.kaikki_valmista()
                return
            if not ongelma.uudelleen:
                await self.laheta_teksti(f"⚠️ **Ristiinvahvistus ei ole käytössä.** {ongelma.teksti}")
                return
        await self.laheta_teksti(
            "⏱️ Nollausta ei tehty 30 minuutissa. Käynnistä kontti uudelleen, "
            "niin saat uuden linkin.")


async def main():
    os.makedirs(PYYNNOT, exist_ok=True)
    lukko = lukitse()  # Lukko on voimassa niin kauan kuin tiedosto on auki.
    botti = Botti(valmistele_avaimet())
    try:
        await botti.aja()
    finally:
        await botti.client.close()
        lukko.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)