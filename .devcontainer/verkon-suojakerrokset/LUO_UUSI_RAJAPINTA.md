# Uuden rajapinnan lisääminen Reitittäjään

Tätä ohjetta käytetään, kun käyttäjä pyytää uutta rajapintaa, esimerkiksi "Lisää Reitittäjään UpCloudin rajapinta".

Varsinaiset vaiheet ovat Reitittäjän omassa ohjeessa. Lue ne aina ennen kuin teet mitään:

```bash
curl -s http://reitittaja:8080/
```

Agentti ei voi muokata Reitittäjän tiedostoja. Agentti kirjoittaa luonnoksen, ja käyttäjä kopioi sen paikoilleen.

## Anna käyttäjälle ohjeet chatissa

Kirjoita kopiointiohjeet suoraan vastaukseesi, numeroituna, ja kerro seuraavat asiat:

- Tiedostot asetetaan **isäntäkoneella, kontin ulkopuolella**. Devcontainerin VS Codessa `reitittaja/` ja `portieeri/` näkyvät tyhjinä.
- Käyttäjän pitää tarkistaa rivit ennen kopiointia: `kohde` on palvelun oikea osoite, ja rivit viittaavat vain tämän palvelun omaan salaisuuteen. Älä koskaan viittaa toisen rajapinnan salaisuuteen.
- Uudelleenkäynnistystä ei tarvita. Muutokset tulevat voimaan heti, ellei `reitittaja.py` ole muuttunut.
- Jos rajapinta ei vastaa heti, kokeile uudelleen muutaman sekunnin kuluttua ja kerro sen jälkeen tulos.

## Portieerin esto

Portieeri voi estää agentin omat ulosmenevat kutsut, kuten dokumentaation haun. Se ei koske Reitittäjän kutsuja rajapintaan. Jos dokumentaation haku estyy tai jää odottamaan, pyydä käyttäjää tarkistamaan puhelimen lupakysely.

Älä päättele, että Portieeri estää rajapinnan, ennen kuin olet tarkistanut Reitittäjän vastauksen. Jos Reitittäjä vastaa 401, 403 tai 404, syy on Reitittäjän puolella: token, polku tai rajapinnan määritys.

## Jos Reitittäjä ei vastaa

Jos `curl` ei saa yhteyttä Reitittäjään, kerro käyttäjälle, että Reitittäjä ei ole käynnissä. Älä käytä vaihtoehtoista reittiä.
