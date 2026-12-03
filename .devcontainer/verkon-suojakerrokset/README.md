# Verkon suojakerrokset

Kontti suojaa ympäristöäsi kahdella kerroksella:

- **[Reitittäjä](reitittaja/README.md)** pitää API-avaimet piilossa agentin kontilta. Se on aina käytössä.
- **[Portieeri](portieeri/README.md)** rajoittaa agentin kontin verkkoyhteyksiä. Se on valinnainen.

## Näin Reitittäjä toimii

1. Agentin kontista lähtee API-kutsu Reitittäjälle ilman avainta.
2. Reitittäjä lisää kutsuun oikean API-avaimen.
3. Kutsu jatkaa API-palveluun, ja vastaus palaa konttiin.
4. Avain ei näy kontissa missään vaiheessa.

Poikkeus on Claude Code: siihen kirjaudutaan kontissa, joten sen kirjautumistunnus on agentin kontissa ja agentin luettavissa.

Tarkemmat tiedot ja avainten lisäys: [Reitittäjän README](reitittaja/README.md).

## Näin Portieeri toimii

1. Agentin kontista yritetään ottaa yhteyttä johonkin verkkopalveluun.
2. Portieeri tarkistaa säännöistä, onko osoite sallittu vai estetty.
3. Sallittu yhteys jatkuu verkkopalveluun. Estetty pysähtyy Portieeriin.
4. Uudesta osoitteesta Portieeri kysyy puhelimeesi: Salli 24h, Salli aina tai Estä.
5. Vastauksesi tallentuu sääntöihin, eikä samaa osoitetta kysytä uudelleen.

Tarkemmat tiedot ja säännöt: [Portieerin README](portieeri/README.md).

### Portieeri käyttää näitä ohjelmistoja

| Ohjelmisto | Käyttö | Lisätietoja |
|---|---|---|
| [Squid](http://www.squid-cache.org) | HTTP-välityspalvelin, joka välittää liikenteen ja estää kiellettyjä osoitteita | |
| [Matrix](https://matrix.org) | Avoin viestintäprotokolla. Portieeri ja FluffyChat keskustelevat sen kautta. | [Protokollan määritys](https://spec.matrix.org) |
| [matrix-nio](https://github.com/matrix-nio/matrix-nio) | Python-kirjasto, jolla Portieeri käyttää Matrixia | |
| [FluffyChat](https://fluffychat.im/) | Matrix-asiakas puhelimessa. Hyväksyt yhteydet ja luvat sillä. | |

Oletuspalvelin on `matrix.org`. Alustus kysyy, haluatko käyttää jotain muuta Matrix-palvelinta.

## Asenna puhelimeesi: FluffyChat

Portieeri ei toimi ilman sovellusta. Asenna **[FluffyChat](https://fluffychat.im/)** puhelimeesi ja luo sillä tili. Sovellus löytyy App Storesta ja Google Playsta.

Tilin luominen tehdään alustuksen aikana, ks. [alusta.sh](alusta.sh).

Jos et halua käyttää puhelinta, Portieerin voi jättää pois. Silloin kaikki yhteydet päästetään läpi.

## Salaus

Portieerin tili käyttää Matrixin päästä päähän -salausta. Salausavaimet ovat projektin kansiossa `portieeri/data/`. Kansio on versionhallinnan ulkopuolella, eikä sitä saa jakaa.
