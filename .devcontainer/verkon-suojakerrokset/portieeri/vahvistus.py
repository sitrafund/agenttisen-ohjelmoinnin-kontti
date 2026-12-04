"""Portieerin ristiinvahvistus ja emojivahvistus.

FluffyChat varoittaa keskustelun vahvistamattomista laitteista, jos botilla
ei ole ristiinvahvistusavaimia tai omistaja ei ole vahvistanut bottia.
Tämä moduuli hoitaa molemmat:

1. Botti luo itselleen ristiinvahvistusavaimet ja allekirjoittaa niillä
   oman laitteensa.
2. Botti vastaa sovelluksessa aloitettuun emojivahvistukseen. Se on
   vapaaehtoinen lisäsuoja: FluffyChat luottaa bottiin jo, kun sen laitteet
   on allekirjoitettu, mutta emojivahvistus varmistaa avainten aitouden.
"""

import hashlib
import json
import os
from dataclasses import dataclass, field

import vodozemac
from Crypto.PublicKey import ECC
from Crypto.Signature import eddsa
from nio.crypto.sas import Sas as NioSas
from unpaddedbase64 import decode_base64, encode_base64

EMOJIT = NioSas.emoji
PYYNTO = "m.key.verification.request"
VAHVISTUS = "m.key.verification."


def kanoninen(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def ilman_allekirjoituksia(data):
    tulos = dict(data)
    tulos.pop("signatures", None)
    tulos.pop("unsigned", None)
    return tulos


class Avainpari:
    """Ed25519-avainpari ristiinvahvistukseen."""

    def __init__(self, siemen=None):
        self.avain = eddsa.import_private_key(siemen) if siemen else ECC.generate(curve="Ed25519")

    @property
    def siemen(self):
        return encode_base64(self.avain.seed)

    @property
    def julkinen(self):
        return encode_base64(self.avain.public_key().export_key(format="raw"))

    def allekirjoita(self, data):
        allekirjoittaja = eddsa.new(self.avain, "rfc8032")
        return encode_base64(allekirjoittaja.sign(kanoninen(ilman_allekirjoituksia(data))))


class Ristiinvahvistus:
    """Botin ristiinvahvistusavaimet ja laitteen allekirjoitus."""

    def __init__(self, client, kayttaja, laite, polku, loki):
        self.client = client
        self.kayttaja = kayttaja
        self.laite = laite
        self.polku = polku
        self.loki = loki
        self.master = None
        # Kertoo, luotiinko avaimet tällä käynnistyskerralla.
        self.uudet_avaimet = False

    async def pyynto(self, polku, data):
        vastaus = await self.client.send(
            "POST", polku, json.dumps(data),
            headers={"Authorization": f"Bearer {self.client.access_token}",
                     "Content-Type": "application/json"})
        try:
            sisalto = await vastaus.json()
        except ValueError:
            sisalto = {}
        return vastaus.status, sisalto

    async def hae_avaimet(self, kayttaja):
        _, data = await self.pyynto("/_matrix/client/v3/keys/query", {"device_keys": {kayttaja: []}})
        return data

    def lue(self):
        try:
            with open(self.polku, encoding="utf-8") as tiedosto:
                siemenet = json.load(tiedosto)
        except (FileNotFoundError, ValueError):
            return None
        return {nimi: Avainpari(decode_base64(siemen)) for nimi, siemen in siemenet.items()}

    def tallenna(self, avaimet):
        valiaikainen = self.polku + ".uusi"
        kahva = os.open(valiaikainen, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(kahva, "w", encoding="utf-8") as tiedosto:
            json.dump({nimi: pari.siemen for nimi, pari in avaimet.items()}, tiedosto)
        os.replace(valiaikainen, self.polku)

    async def varmista(self):
        """Varmistaa, että botilla on ristiinvahvistus ja sen laite on allekirjoitettu.

        Palauttaa Ongelman tai None, jos kaikki on kunnossa.
        """
        data = await self.hae_avaimet(self.kayttaja)
        palvelimen = data.get("master_keys", {}).get(self.kayttaja)
        omat = self.lue()
        if not (palvelimen and omat
                and f"ed25519:{omat['master'].julkinen}" in palvelimen.get("keys", {})):
            # Palvelimella ei ole avaimia tai ne ovat jonkin muun sovelluksen,
            # esimerkiksi Elementin, luomat. Luodaan ja tallennetaan omat.
            omat = {nimi: Avainpari() for nimi in ("master", "self_signing", "user_signing")}
            ongelma = await self.lataa_avaimet(omat, korvaa=palvelimen is not None)
            if ongelma:
                return ongelma
            self.tallenna(omat)
            self.uudet_avaimet = True
            self.loki("ristiinvahvistusavaimet luotu")
            data = await self.hae_avaimet(self.kayttaja)
        self.master = omat["master"].julkinen
        virhe = await self.allekirjoita_laite(data, omat["self_signing"])
        return Ongelma(virhe) if virhe else None

    async def lataa_avaimet(self, omat, korvaa=False):
        def avain(kaytto, pari):
            return {"user_id": self.kayttaja, "usage": [kaytto],
                    "keys": {f"ed25519:{pari.julkinen}": pari.julkinen}}

        master = avain("master", omat["master"])
        alemmat = {}
        for nimi in ("self_signing", "user_signing"):
            alemmat[nimi] = avain(nimi, omat[nimi])
            alemmat[nimi]["signatures"] = {self.kayttaja: {
                f"ed25519:{omat['master'].julkinen}": omat["master"].allekirjoita(alemmat[nimi])}}
        tila, vastaus = await self.pyynto("/_matrix/client/v3/keys/device_signing/upload", {
            "master_key": master,
            "self_signing_key": alemmat["self_signing"],
            "user_signing_key": alemmat["user_signing"],
        })
        if tila == 401:
            # Palvelin vaatii hyväksynnän. OAuth-palvelimet, kuten matrix.org,
            # kertovat sivun, jolla tilin omistaja hyväksyy avainten nollauksen.
            url = next((arvo["url"] for arvo in vastaus.get("params", {}).values()
                        if isinstance(arvo, dict) and arvo.get("url")), "")
            syy = ("Botin tilillä on jo toisen sovelluksen, esimerkiksi Elementin, luomat "
                   "ristiinvahvistusavaimet." if korvaa else
                   "Palvelin vaatii hyväksynnän ristiinvahvistusavainten luomiseen.")
            return Ongelma(syy, url=url, uudelleen=bool(url))
        if tila != 200:
            return Ongelma(f"Ristiinvahvistusavaimia ei voitu tallentaa: {vastaus.get('error', tila)}")
        return None

    async def allekirjoita_laite(self, data, itse_allekirjoittava):
        laite = data.get("device_keys", {}).get(self.kayttaja, {}).get(self.laite)
        if not laite:
            return "Botin laitteen avaimia ei löytynyt palvelimelta."
        avain_id = f"ed25519:{itse_allekirjoittava.julkinen}"
        if avain_id in laite.get("signatures", {}).get(self.kayttaja, {}):
            return None
        allekirjoitettu = ilman_allekirjoituksia(laite)
        allekirjoitettu["signatures"] = {self.kayttaja: {avain_id: itse_allekirjoittava.allekirjoita(laite)}}
        tila, vastaus = await self.pyynto("/_matrix/client/v3/keys/signatures/upload",
                                          {self.kayttaja: {self.laite: allekirjoitettu}})
        if tila != 200 or vastaus.get("failures"):
            return f"Laitteen allekirjoitus epäonnistui: {vastaus.get('failures') or vastaus}"
        self.loki("botin laite allekirjoitettu ristiinvahvistusavaimella")
        return None


@dataclass
class Ongelma:
    """Syy, miksi ristiinvahvistus ei ole käytössä."""
    teksti: str
    url: str = ""        # tilinhallinnan sivu, jolla avainten nollaus hyväksytään
    uudelleen: bool = False  # kannattaako yrittää myöhemmin uudelleen


@dataclass
class Tila:
    huone: str
    pyynto: str          # pyyntötapahtuman tunnus, toimii vahvistuksen tunnuksena
    laite: str           # omistajan laite
    sas: object = field(default_factory=vodozemac.Sas)
    oma_avain: str = ""
    aloitus: dict = None
    mac_tapa: str = ""
    sovittu: object = None


class Vahvistaja:
    """Vastaa omistajan aloittamaan emojivahvistukseen keskustelussa."""

    def __init__(self, botti, kayttaja, laite, omistaja, ristiinvahvistus, loki):
        self.botti = botti
        self.kayttaja = kayttaja
        self.laite = laite
        self.omistaja = omistaja
        self.ristiinvahvistus = ristiinvahvistus
        self.loki = loki
        self.tilat = {}

    @staticmethod
    def koskee(tapahtuma):
        if getattr(tapahtuma, "msgtype", None) == PYYNTO:
            return True
        return getattr(tapahtuma, "type", "").startswith(VAHVISTUS)

    async def laheta(self, tila, tyyppi, sisalto):
        sisalto["m.relates_to"] = {"rel_type": "m.reference", "event_id": tila.pyynto}
        await self.botti.laheta(VAHVISTUS + tyyppi, sisalto, huone=tila.huone)

    async def keskeyta(self, tila, koodi, syy):
        await self.laheta(tila, "cancel", {"code": koodi, "reason": syy})
        self.tilat.pop(tila.pyynto, None)
        self.loki(f"vahvistus keskeytetty: {syy}")
        await self.botti.laheta_teksti(f"⚠️ Vahvistus keskeytyi: {syy}", huone=tila.huone)

    async def kasittele(self, huone_id, tapahtuma):
        sisalto = tapahtuma.source.get("content", {})
        if getattr(tapahtuma, "msgtype", None) == PYYNTO:
            await self.pyynto(huone_id, tapahtuma.event_id, sisalto)
            return
        tila = self.tilat.get(sisalto.get("m.relates_to", {}).get("event_id"))
        if not tila:
            return
        vaihe = tapahtuma.type[len(VAHVISTUS):]
        if vaihe == "start":
            await self.aloitus(tila, sisalto)
        elif vaihe == "key":
            await self.avain(tila, sisalto)
        elif vaihe == "mac":
            await self.tunniste(tila, sisalto)
        elif vaihe == "cancel":
            self.tilat.pop(tila.pyynto, None)
            self.loki(f"omistaja keskeytti vahvistuksen: {sisalto.get('reason', '')}")

    async def pyynto(self, huone_id, pyynto_id, sisalto):
        if sisalto.get("to") != self.kayttaja or "m.sas.v1" not in sisalto.get("methods", []):
            return
        tila = Tila(huone_id, pyynto_id, sisalto.get("from_device", ""))
        tila.oma_avain = tila.sas.public_key.to_base64()
        self.tilat[pyynto_id] = tila
        self.loki("vahvistuspyyntö vastaanotettu")
        await self.laheta(tila, "ready", {"from_device": self.laite, "methods": ["m.sas.v1"]})

    async def aloitus(self, tila, sisalto):
        if sisalto.get("method") != "m.sas.v1":
            return await self.keskeyta(tila, "m.unknown_method", "vain emojivahvistus on tuettu")
        macit = sisalto.get("message_authentication_codes", [])
        tila.mac_tapa = next((t for t in ("hkdf-hmac-sha256.v2", "hkdf-hmac-sha256") if t in macit), "")
        sasit = [s for s in ("emoji", "decimal") if s in sisalto.get("short_authentication_string", [])]
        if ("curve25519-hkdf-sha256" not in sisalto.get("key_agreement_protocols", [])
                or "sha256" not in sisalto.get("hashes", []) or not tila.mac_tapa or "emoji" not in sasit):
            return await self.keskeyta(tila, "m.unknown_method", "tuntematon vahvistustapa")
        tila.aloitus = sisalto
        sitoumus = encode_base64(hashlib.sha256(tila.oma_avain.encode() + kanoninen(sisalto)).digest())
        await self.laheta(tila, "accept", {
            "method": "m.sas.v1",
            "key_agreement_protocol": "curve25519-hkdf-sha256",
            "hash": "sha256",
            "message_authentication_code": tila.mac_tapa,
            "short_authentication_string": sasit,
            "commitment": sitoumus,
        })

    async def avain(self, tila, sisalto):
        if tila.aloitus is None or tila.sovittu is not None:
            return
        toisen = sisalto.get("key", "")
        await self.laheta(tila, "key", {"key": tila.oma_avain})
        tila.sovittu = tila.sas.diffie_hellman(vodozemac.Curve25519PublicKey.from_base64(toisen))
        tiedot = "|".join(["MATRIX_KEY_VERIFICATION_SAS", self.omistaja, tila.laite, toisen,
                           self.kayttaja, self.laite, tila.oma_avain, tila.pyynto])
        emojit = [EMOJIT[i] for i in tila.sovittu.bytes(tiedot).emoji_indices]
        rivi = "  ".join(merkki for merkki, _ in emojit)
        await self.botti.laheta_teksti(
            f"🔐 **Vertaa emojeja**\n\n{rivi}\n\n"
            "Jos sovelluksesi näyttää samat emojit samassa järjestyksessä, vahvista siellä.",
            huone=tila.huone)

    def mac(self, tila, syote, tiedot):
        if tila.mac_tapa == "hkdf-hmac-sha256.v2":
            return tila.sovittu.calculate_mac(syote, tiedot)
        return tila.sovittu.calculate_mac_invalid_base64(syote, tiedot)

    async def tunniste(self, tila, sisalto):
        if tila.sovittu is None:
            return
        # Omistajan avainten tarkistus: laite ja pääavain.
        tunnetut = {}
        laite = self.botti.client.device_store.active_user_devices(self.omistaja)
        for omistajan_laite in laite:
            if omistajan_laite.id == tila.laite:
                tunnetut[f"ed25519:{tila.laite}"] = omistajan_laite.ed25519
        data = await self.ristiinvahvistus.hae_avaimet(self.omistaja)
        tunnetut.update(data.get("master_keys", {}).get(self.omistaja, {}).get("keys", {}))

        perus = ("MATRIX_KEY_VERIFICATION_MAC" + self.omistaja + tila.laite
                 + self.kayttaja + self.laite + tila.pyynto)
        macit = sisalto.get("mac", {})
        if self.mac(tila, ",".join(sorted(macit)), perus + "KEY_IDS") != sisalto.get("keys"):
            return await self.keskeyta(tila, "m.key_mismatch", "avaimet eivät täsmää")
        tarkistettu = 0
        for avain_id, arvo in macit.items():
            if avain_id not in tunnetut:
                continue
            if self.mac(tila, tunnetut[avain_id], perus + avain_id) != arvo:
                return await self.keskeyta(tila, "m.key_mismatch", "avaimet eivät täsmää")
            tarkistettu += 1
        if not tarkistettu:
            return await self.keskeyta(tila, "m.key_mismatch", "omistajan avaimia ei voitu tarkistaa")

        # Omistaja vahvisti emojit. Lähetetään botin omat avaimet.
        perus = ("MATRIX_KEY_VERIFICATION_MAC" + self.kayttaja + self.laite
                 + self.omistaja + tila.laite + tila.pyynto)
        omat = {f"ed25519:{self.laite}": self.botti.client.olm.account.identity_keys["ed25519"]}
        if self.ristiinvahvistus.master:
            omat[f"ed25519:{self.ristiinvahvistus.master}"] = self.ristiinvahvistus.master
        await self.laheta(tila, "mac", {
            "mac": {avain_id: self.mac(tila, avain, perus + avain_id) for avain_id, avain in omat.items()},
            "keys": self.mac(tila, ",".join(sorted(omat)), perus + "KEY_IDS"),
        })
        await self.laheta(tila, "done", {})
        self.tilat.pop(tila.pyynto, None)
        self.loki("vahvistus valmis")
        await self.botti.laheta_teksti("✅ Portieeri on vahvistettu emojeilla.", huone=tila.huone)