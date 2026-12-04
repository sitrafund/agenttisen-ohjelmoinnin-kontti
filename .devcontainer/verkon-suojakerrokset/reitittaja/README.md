# Reitittäjä

Reitittäjä pitää API-avaimet ja tokenit piilossa agentin kontilta. Agentti lähettää kutsun Reitittäjälle ilman avainta, ja Reitittäjä lisää siihen oikean salaisuuden.

```
  ┌────────────────┐   ┌────────────┐   ┌─────────────┐
  │ Agentin kontti │──▶│ Reitittäjä │──▶│ API-palvelu │
  └────────────────┘   └─────┬──────┘   └─────────────┘
                             │
                ┌────────────┴─────────────┐
                │ rajapinnat.toml  +  .env │
                └──────────────────────────┘
```

1. Agentti kutsuu osoitetta `http://reitittaja:8080/<rajapinta>/<polku>`.
2. Reitittäjä poistaa kutsusta agentin omat tunnisteet ja lisää oikean salaisuuden.
3. Kutsu jatkaa osoitteeseen `<kohde>/<polku>`, ja vastaus palaa agentille sellaisenaan, myös suoratoistettuna.
4. Salaisuus ei näy agentin kontissa missään vaiheessa.

Valmiina ovat Mistral Vibe (`mistral`), git pull ja push (`github`) sekä GitHubin REST-rajapinta (`github-api`). Agentin kontti on valmiiksi asetettu käyttämään niitä. Claude Code ei kulje Reitittäjän kautta: se käyttää kontissa tilauskirjautumista, jonka tunnusta Anthropicin käyttöehdot eivät salli välittää välipalvelimen kautta. Clauden tunnus on siksi agentin kontissa ja agentin luettavissa.

## Uuden rajapinnan lisääminen

1. Pyydä agenttia lisäämään haluamasi rajapinta, esimerkiksi:

   ```text
   Lisää Reitittäjään OpenAI:n rajapinta.
   ```

2. Agentti hakee osoitteesta `http://reitittaja:8080/` nykyiset rajapinnat, puuttuvat salaisuudet ja mallin. Se antaa sinulle kaksi kopioitavaa osaa, esimerkiksi:

   ```toml
   # rajapinnat.toml
   [openai]
   kohde = "https://api.openai.com"
   otsakkeet = { authorization = "Bearer ${OPENAI_API_KEY}" }
   ```

   ```
   # .env
   OPENAI_API_KEY=oikea-avain-tähän
   ```

3. Lisää `rajapinnat.toml`-osa tiedoston loppuun. Tiedosto on tässä kansiossa.
4. Hae avain palveluntarjoajalta ja lisää `.env`-rivi tiedostoon `.env`, samassa kansiossa.
5. Pyydä agenttia tarkistamaan rajapinta. Se kutsuu osoitetta `http://reitittaja:8080/openai/...`.

Tee muutokset **isäntäkoneella, kontin ulkopuolella**. Devcontainerin VS Codessa tämä kansio näkyy tyhjänä, koska agentti ei saa nähdä sitä. Agentti ei voi kirjoittaa näihin tiedostoihin, joten salaisuus ei koskaan kulje agentin kautta. Muutokset tulevat voimaan heti, ilman uudelleenkäynnistystä.

Tiedostot:

| Tiedosto | Tehtävä |
|---|---|
| `reitittaja.py` | Reitittäjä. Vain Pythonin standardikirjasto |
| `rajapinnat.toml` | Rajapinnat: osoite ja mihin kohtaan kutsua salaisuus lisätään. Ei salaisuuksia |
| `.env` | Salaisuudet muodossa `NIMI=arvo`. `alusta.sh` luo sen tyhjänä. Ei versionhallinnassa |
| `testi_reitittaja.py` | Testit |
| `Dockerfile` | Kontin image |

Agentti ei näe tätä kansiota: `docker-compose.yml` piilottaa sen agentin kontista. Agentin kontti tavoittaa Reitittäjän osoitteella `reitittaja`, ja liikenne sinne ohittaa Portieerin (`NO_PROXY`). Reitittäjä lukee tiedostot jokaisella kutsulla, joten muutokset tulevat voimaan heti.

## Salaisuuksien lisääminen

Kirjoita tiedostoon `.env` ne salaisuudet, joita käytät:

```
MISTRAL_API_KEY=...
GITHUB_TOKEN=github_pat_...
```

- **Mistral:** Viben selainkirjautuminen luo tavallisen API-avaimen, joten Le Chat -tilauksen avain käy. Jos olet jo kirjautunut Vibeen kontissa, avain on kontin tiedostossa `~/.vibe/.env`. Siirrä se tänne ja poista tiedosto kontista, koska agentti voi lukea sen.
- **GitHub:** luo [fine-grained token](https://github.com/settings/personal-access-tokens), joka on rajattu vain projektin repoihin ja jolla on oikeus *Contents: Read and write*. Repot voi rajata lisäksi tiedostossa `rajapinnat.toml` kentällä `polut`, esim. `polut = ["/omistaja/repo.git/*"]`.

Kentät:

| Kenttä | Tehtävä |
|---|---|
| `kohde` | Rajapinnan osoite. Aina `https` |
| `otsakkeet` | Kutsuun lisättävät otsakkeet |
| `parametrit` | Kutsuun lisättävät kyselyparametrit, kun avain kulkee osoitteessa (`?key=...`) |
| `basic` | HTTP Basic -tunnistus muodossa `"käyttäjä:salasana"` |
| `polut` | Vapaaehtoinen: vain nämä polut sallitaan, esim. `["/v1/*"]` |

Salaisuuksiin viitataan muodossa `${NIMI}`.

Muita rajapintoja, joiden avaimet kannattaa suojata: muut tekoälypalvelut (OpenAI, Gemini, Hugging Face, OpenRouter), pakettirekisterit (npm, PyPI-julkaisu, GitHub Packages), projektin palvelut (Supabase, Vercel, Netlify, Sentry, Stripe) ja hakupalvelut.

## Mihin Reitittäjä ei sovi

Reitittäjä toimii, kun salaisuus on kiinteä arvo otsakkeessa tai osoitteessa. Esimerkiksi Azure OpenAI (`api-key`-otsake) ja Gemini API (`x-goog-api-key`) toimivat. Se ei toimi, kun:

- kutsu pitää allekirjoittaa salaisuudella, jolloin allekirjoitus on jokaisella kutsulla eri (AWS, Azure Storagen Shared Key)
- tunnus vanhenee ja pitää uusia jatkuvasti (Googlen palvelutilit, OAuth-kirjautumiset)
- yhteys on WebSocket tai vaatii asiakasvarmenteen.

## Turvallisuus

- Reitittäjä välittää kutsuja vain tiedostossa `rajapinnat.toml` nimettyihin osoitteisiin. Se ei ole yleinen välityspalvelin.
- Reitittäjä ei sido salaisuutta tiettyyn kohteeseen: mikä tahansa rajapinta voi viitata mihin tahansa `.env`-tiedoston salaisuuteen. Suoja on se, että vain sinä muokkaat tiedostoa `rajapinnat.toml`. Kun kopioit agentin ehdottamia rivejä, tarkista, että `kohde` on palvelun oikea osoite ja että rivit viittaavat vain kyseisen palvelun omaan salaisuuteen.
- Salaisuus lähetetään vain `https`-yhteydellä. Uudelleenohjauksia Reitittäjä ei seuraa, joten salaisuus ei päädy muihin osoitteisiin.
- Polut, jotka yrittävät kiertää `polut`-rajauksen (`..`, `//`, koodatut merkit), torjutaan.
- Lokiin kirjataan vain metodi, polku ja tila. Kyselyosaa ja otsakkeita ei kirjata.
- Agentti voi käyttää rajapintaa kaikkeen, mihin salaisuus oikeuttaa. Rajaa siksi oikeudet jo avainta tai tokenia luodessa.

## Testit

```bash
python3 -B testi_reitittaja.py
```

GitHub Actions ajaa testit automaattisesti, kun tämän kansion tiedostot muuttuvat.

## Lokit

```bash
docker logs <projekti>-suojattu-reitittaja-1
```
