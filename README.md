# Agenttisen ohjelmoinnin kontti

Agenttista ohjelmointia varten rakennettu kehitysympäristö, joka hyödyntää VS Code Dev Containersia. Tekoälyn pääsy rajoittuu kontin sisälle, ja työskentely-ympäristö on selkeästi eriytetty muusta järjestelmästä.

## Kansiorakenne

```
/
├── .devcontainer/
│   ├── perus/                   # Perus: kontti, joka näkee koneeltasi vain project/-kansion
│   └── verkon-suojakerrokset/   # Verkon suojakerrokset: kontti, Portieeri ja Reitittäjä
│       ├── agentti/             # Agentin kontti ja VS Coden siltojen sulku (kovennus.sh), myös Perus käyttää
│       ├── alusta.sh            # Alustusskripti, aja ennen ensimmäistä käynnistystä
│       ├── docker-compose.yml   # Konttien ja verkkojen määrittely
│       ├── portieeri/           # Verkkoyhteyksien valvonta, ks. portieeri/README.md
│       ├── reitittaja/          # API-avainten piilotus, ks. reitittaja/README.md
│       └── saannot/             # Portieerin säännöt
├── project/                     # Oma sovelluksesi
└── README.md
```

## Kaksi vaihtoehtoa

- **Perus:** agentti toimii kontissa ja näkee koneeltasi vain `project/`-kansion. Verkkoa ei rajoiteta, ja kontissa annetut avaimet ovat agentin luettavissa. Ei vaadi alustusta.
- **Verkon suojakerrokset:** agentin kontilla ei ole suoraa yhteyttä ulos. Liikenne kulkee [Portieerin](.devcontainer/verkon-suojakerrokset/portieeri/README.md) kautta, joka kysyy uusista osoitteista luvan puhelimeesi. Portieeri on valinnainen. [Reitittäjä](.devcontainer/verkon-suojakerrokset/reitittaja/README.md) piilottaa API-avaimet ja tokenit agentilta. Agentti näkee repon juuresta vain `project/`-kansion, johon se voi kirjoittaa, ja kontin asetukset vain luku -tilassa.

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
Luo ristinolla-peli project-kansioon ja porttiin 3000
```

## Lisenssi ja vastuuvapaus

Tämä ohjelmisto on avointa lähdekoodia lisenssillä MIT (ks. [LICENSE](LICENSE)). Sitä saa käyttää, kopioida, muokata ja jakaa ilman rajoituksia, kunhan tekijänoikeusilmoitus ja lisenssiteksti säilytetään.

Ohjelmisto toimitetaan sellaisenaan (”as is”) ilman takuita, suoria eikä epäsuoria, mukaan lukien kaupallinen hyödynnettävyys ja soveltuvuus tiettyyn käyttötarkoitukseen. Tekijät eivät tarjoa tukea. Tekijät eivät vastaa ohjelmiston käytöstä tai käyttämättömyydestä aiheutuvista vahingoista. Käyttäjä vastaa itse siitä, miten ohjelmistoa käyttää ja miten se on konfiguroitu.

*Suomeksi:* Ohjelmisto on avointa lähdekoodia MIT-lisenssillä. Lisenssin englanninkielinen teksti tiedostossa LICENSE on voimassa oleva teksti. Ohjelmisto toimitetaan sellaisenaan ilman takuuta ja tukea, eikä tekijöillä ole vastuuta sen käytöstä aiheutuvista vahingoista.

Onnea ohjelmointiin 🤖
