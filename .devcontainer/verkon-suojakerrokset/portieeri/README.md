# Portieeri

Portieeri rajoittaa agentin kontin verkkoyhteyksiä. Kaikki agentin liikenne ulos kulkee sen kautta. Uudesta osoitteesta Portieeri kysyy lupaa puhelimeesi FluffyChat-sovelluksessa.

```
  ┌────────────────┐   ┌───────────┐   ┌───────────────┐
  │ Agentin kontti │──▶│ Portieeri │──▶│ Verkkopalvelu │
  └────────────────┘   └─────┬─────┘   └───────────────┘
                             │
                 ┌───────────┴───────────┐
                 │                       │
          ┌──────┴──────┐         ┌──────┴──────┐
          │   Säännöt   │         │   Puhelin   │
          │ saannot.txt │         │ FluffyChat  │
          └─────────────┘         └─────────────┘
```

1. Agentin kontista yritetään ottaa yhteyttä johonkin verkkopalveluun.
2. Portieeri tarkistaa säännöistä, onko osoite sallittu vai estetty.
3. Sallittu yhteys jatkuu verkkopalveluun. Estetty pysähtyy Portieeriin.
4. Uudesta osoitteesta Portieeri kysyy puhelimeesi: Salli 24h, Salli aina tai Estä.
5. Vastauksesi tallentuu sääntöihin, eikä samaa osoitetta kysytä uudelleen.

Portieeri otetaan käyttöön skriptillä `alusta.sh` (ks. [pää-README](../../../README.md)). Se on valinnainen: jos se ei ole käytössä, yhteydet internetiin päästetään läpi kysymättä. Tiedoston `saannot.txt` estetyt IP-alueet (paikallinen verkko ja oma koneesi) ovat silloinkin voimassa. Nimillä tehdyt estot ja sallinnat eivät ole, ja IP-alueiden muutokset tulevat voimaan vasta, kun Portieerin kontti käynnistetään uudelleen.

**Yksi projekti, yksi laite.** Jokainen projekti alustetaan omalla `alusta.sh`-ajollaan. Samaa Portieerin tiliä voi käyttää kaikissa projekteissa: alustus luo tilille projektikohtaisen laitteen ja keskustelun. Tiedostoa `portieeri/.env` ei voi kopioida toiseen projektiin, koska laitteen salausavaimet ovat projektin kansiossa `portieeri/data/` eivätkä siirry tiedoston mukana. Jos tiedosto on kopioitu, kontin käynnistys pysähtyy ja neuvoo alustamaan Portieerin uudelleen. Reitittäjän `.env`-tiedoston voi kopioida.

Ristiinvahvistuksen `portieeri/data/ristiinvahvistus.json` voi kopioida toiseen projektiin, jotta uusi projekti ei pyydä tilin identiteetin nollausta. Älä kopioi kansiota `portieeri/data/avaimet/`, koska se sisältää laitteen avaimet.

## Tiedostot

| Tiedosto | Tehtävä |
|---|---|
| `Dockerfile` | Kontin image: Squid ja Python |
| `kaynnista.sh` | Kontin käynnistys: Squid etualalle, botti taustalle |
| `squid.conf` | Squidin asetukset: mitkä yhteydet Squid estää itse ja milloin se kysyy tarkistimelta |
| `tarkistin.py` | Squidin apuohjelma: vastaa jokaisesta uudesta osoitteesta OK tai ERR |
| `saannot.py` | Sääntötiedostojen muoto, lukeminen ja kirjoittaminen. Tarkistin ja botti käyttävät tätä |
| `botti.py` | Matrix-botti: lähettää kyselyt puhelimeen ja tallentaa vastaukset |
| `vahvistus.py` | Botin ristiinvahvistus ja emojivahvistus FluffyChatissa |
| `testi_saannot.py` | Sääntöjen ja tarkistimen testit |
| `.env` | `alusta.sh`:n luomat asetukset ja Matrix-tunnukset. Ei versionhallinnassa |

Säännöt ovat kansiossa [`../saannot/`](../saannot/): yleiset säännöt tiedostossa `saannot.txt` ja puhelimella tehdyt päätökset tiedostossa `saannot-<projekti>.txt`. Tiedostojen muoto on kuvattu `saannot.txt`:n alussa.

## Näin osat toimivat yhdessä

Kontissa toimii kolme prosessia. Ne vaihtavat tietoa tiedostojen ja putken kautta, eivät kutsu toisiaan suoraan.

- **Squid** välittää agentin liikenteen. Uudesta osoitteesta se kysyy tarkistimelta ja muistaa myönteisen vastauksen minuutin.
- **Tarkistin** lukee säännöt. Tuntemattomasta osoitteesta se vastaa ERR ja kirjoittaa hyväksyntäpyynnön kansioon `/var/lib/portieeri/pyynnot/`.
- **Botti** lukee pyynnöt, lähettää niistä kyselyn puhelimeen ja kirjoittaa vastauksen tiedostoon `saannot-<projekti>.txt`. Tarkistin huomaa muuttuneen tiedoston seuraavalla kerralla.

Estetyt IP-osoitteet ja -alueet valvoo lisäksi Squid itse. Näin esto pätee myös nimiin, jotka osoittavat estettyyn osoitteeseen.

## Botin komennot

Lähetä viestinä Portieeri-keskusteluun:

- `säännöt` – listaa projektin omat säännöt
- `poista <kohde>` – poistaa kohteen säännön
- `luota <laite>` – hyväksyy tilillesi kirjautuneen uuden laitteen

## Testit

```bash
python3 -B testi_saannot.py
```

Testit tarvitsevat vain Pythonin standardikirjaston. GitHub Actions ajaa ne automaattisesti, kun tämän kansion tiedostot muuttuvat. Botin ja emojivahvistuksen voi testata vain oikealla Matrix-tilillä ja puhelimella.

## Lokit

```bash
docker logs <projekti>-suojattu-portieeri-1
```

Lokissa näkyvät Squidin pääsyloki, tarkistimen päätökset (`portieeri:`) ja botin tapahtumat (`botti:`).
