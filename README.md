# Agenttisen ohjelmoinnin kontti

Agenttista ohjelmointia varten rakennettu kehitysympäristö, joka hyödyntää VS Code Dev Containersia. Tekoälyn pääsy rajoittuu kontin sisälle, ja työskentely-ympäristö on selkeästi eriytetty muusta järjestelmästä.

Oma sovelluksesi tulee `project/`-kansioon. Agentti näkee koneeltasi vain sen.

## Kaksi konttivaihtoehtoa

### 1. Perus

Agentti toimii kontissa ja näkee koneeltasi vain `project/`-kansion. Verkkoa ei rajoiteta, ja kontissa annetut avaimet ovat agentin luettavissa. Ei vaadi alustusta.

### 2. Verkon suojakerrokset

Agentin kontilla ei ole suoraa yhteyttä ulos. Agentti näkee repon juuresta vain `project/`-kansion, johon se voi kirjoittaa, ja kontin asetukset vain luku -tilassa.

Kontti suojaa ympäristöäsi kahdella kerroksella:

- [Reitittäjä](.devcontainer/verkon-suojakerrokset/reitittaja/README.md) pitää API-avaimet ja tokenit piilossa agentin kontilta. Se on aina käytössä. [Uuden rajapinnan](.devcontainer/verkon-suojakerrokset/reitittaja/README.md#uuden-rajapinnan-lisääminen) saa pyytämällä agentilta.
- [Portieeri](.devcontainer/verkon-suojakerrokset/portieeri/README.md) rajoittaa agentin kontin verkkoyhteyksiä ja kysyy uusista osoitteista luvan puhelimesi kautta. Tässä käytetään [FluffyChat](https://fluffychat.im)-ohjelmaa sekä [Matrix](https://matrix.org)-verkkoa. Portieerin käyttöönotto on valinnaista.

Samaa tarkoitusta palvelee esimerkiksi Dockerin [Docker Sandboxes](https://docs.docker.com/ai/sandboxes/) (`sbx`). Se eristää agentin omaan virtuaalikoneeseensa, joten sen eristys on vahvempi. Tämä kontti on kevyempi ja kokonaan avointa lähdekoodia, mutta kukaan ei ylläpidä sitä puolestasi: vastaat itse sen tietoturvasta ja päivityksistä.

## Käyttöönotto

### Vaatimukset

- Docker-ympäristö (ks. [Dockerin asennus](#dockerin-asennus))
- [VS Code](https://code.visualstudio.com)
- VS Code -laajennus: [Dev Containers](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)

### Dockerin asennus

Kontti toimii missä tahansa Docker Engine -ympäristössä. Docker Desktop ei ole pakollinen. macOS:ssä voi ajaa Docker Engineä esimerkiksi Colima-ohjelmalla ja Windowsissa WSL 2:lla.

### Käynnistys

1. Kloonaa repositorio:
   ```bash
   git clone --depth 1 https://github.com/sitrafund/agenttisen-ohjelmoinnin-kontti.git projektin-nimi
   ```

2. Siirry kansioon:
   ```bash
   cd projektin-nimi
   ```

3. Jos käytät verkon suojakerroksia, aja alustusskripti ja seuraa ohjeita. Perus-kontti ei tarvitse tätä.
   ```bash
   bash .devcontainer/verkon-suojakerrokset/alusta.sh
   ```

4. Avaa kansio VS Codessa:
   ```bash
   code .
   ```

5. VS Code tunnistaa `.devcontainer/`-kansion ja ehdottaa: **"Reopen in Container"** — klikkaa sitä ja valitse sitten **"Perus"** tai **"Verkon suojakerrokset"**.

6. Odota, että kontti rakentuu. Tämän jälkeen olet kehitysympäristössä.

### Claude Coden käyttö

Avaa VS Coden terminaali ja kirjoita:
```bash
claude
```

### Mistral Viben käyttö

```bash
vibe
```

### Tunnistautuminen

Ensimmäisellä kerralla sinun tulee tunnistautua. Tunnistautuminen ei välttämättä toimi VS Coden terminaalissa. Tällöin avaa Macin oma terminaali, siirry kontin sisään ja kirjoita `claude` tai `vibe`:

```bash
docker ps                         # kontin nimi, suojakerroksissa <projekti>-suojattu-agentti-1
docker exec -it -u node <kontin-nimi> bash
claude
```

Tunnistautumisen jälkeen sessio säilyy ja voit jatkaa VS Coden terminaalissa.

### Salaisuudet verkon suojakerroksissa

Verkon suojakerroksissa Mistral Vibe ja git kulkevat [Reitittäjän](.devcontainer/verkon-suojakerrokset/reitittaja/README.md) kautta, joka lisää kutsuihin API-avaimet ja tokenit. Agentti ei näe niitä. Kirjoita ne isäntäkoneella tiedostoon `.devcontainer/verkon-suojakerrokset/reitittaja/.env`:

```
MISTRAL_API_KEY=...
GITHUB_TOKEN=github_pat_...
```

Vibeen ei tällöin kirjauduta kontissa.

**Claude Code on poikkeus.** Se ei kulje Reitittäjän kautta, vaan siihen kirjaudutaan kontissa kuten yllä. Clauden kirjautumistunnus tallentuu silloin agentin konttiin, ja agentti voi lukea sen.

Uuden rajapinnan saat lisättyä pyytämällä agenttia: *"Lisää Reitittäjään OpenAI:n rajapinta."* Agentti antaa kopioitavat rivit, jotka lisäät Reitittäjän kansioon. Lue rivit ennen kopiointia: tarkista, että `kohde` on palvelun oikea osoite ja että rivit viittaavat vain kyseisen palvelun omaan salaisuuteen. Rivi, jossa on esimerkiksi `${GITHUB_TOKEN}` ja vieras kohde, lähettäisi tokenisi sinne.

## Dev Container -ominaisuudet

Kontissa on valmiiksi asennettuna:
- Claude Code
- Mistral Vibe

## Kokeile

Pyydä Claudea tai Mistral Vibeä luomaan peli:

```
Tee ristinollapeli yhteen HTML-tiedostoon project-kansioon
```

Avaa tiedosto selaimessa koneesi `project/`-kansiosta.

## Lisenssi ja vastuuvapaus

Tämä ohjelmisto on avointa lähdekoodia lisenssillä MIT (ks. [LICENSE](LICENSE)). Sitä saa käyttää, kopioida, muokata ja jakaa ilman rajoituksia, kunhan tekijänoikeusilmoitus ja lisenssiteksti säilytetään. Lisenssin englanninkielinen teksti on voimassa oleva teksti.

Ohjelmisto toimitetaan sellaisenaan (”as is”) ilman takuita, suoria eikä epäsuoria, mukaan lukien kaupallinen hyödynnettävyys ja soveltuvuus tiettyyn käyttötarkoitukseen. Tekijät eivät tarjoa tukea. Tekijät eivät vastaa ohjelmiston käytöstä tai käyttämättömyydestä aiheutuvista vahingoista. Käyttäjä vastaa itse siitä, miten ohjelmistoa käyttää ja miten se on konfiguroitu.

Onnea ohjelmointiin 🤖
