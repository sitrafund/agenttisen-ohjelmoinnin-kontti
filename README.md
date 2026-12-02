# Agenttisen ohjelmoinnin kontti

Agenttista ohjelmointia varten rakennettu kehitysympäristö, joka hyödyntää VS Code Dev Containersia. Tekoälyn pääsy rajoittuu kontin sisälle, ja työskentely-ympäristö on selkeästi eriytetty muusta järjestelmästä.

## Kansiorakenne

```
/
├── .devcontainer/
│   ├── perus/                   # Perus: pelkkä kehityskontti
│   └── verkon-suojakerrokset/   # Verkon suojakerrokset: kontti, Portieeri ja Reitittäjä
│       ├── agentti/             # Agentin kontti ja VS Coden siltojen sulku (kovennus.sh)
│       ├── alusta.sh            # Alustusskripti, aja ennen ensimmäistä käynnistystä
│       ├── docker-compose.yml   # Konttien ja verkkojen määrittely
│       ├── portieeri/           # Verkkoyhteyksien valvonta, ks. portieeri/README.md
│       ├── reitittaja/          # API-avainten piilotus (tulossa), ks. reitittaja/README.md
│       └── saannot/             # Portieerin säännöt
├── project/                     # Oma sovelluksesi
└── README.md
```

## Kaksi vaihtoehtoa

- **Perus:** kehityskontti ilman verkon rajoituksia. Ei vaadi alustusta.
- **Verkon suojakerrokset:** agentin kontilla ei ole suoraa yhteyttä ulos. Liikenne kulkee [Portieerin](.devcontainer/verkon-suojakerrokset/portieeri/README.md) kautta, joka kysyy uusista osoitteista luvan puhelimeesi. Portieeri on valinnainen. [Reitittäjä](.devcontainer/verkon-suojakerrokset/reitittaja/README.md) tulee piilottamaan API-avaimet agentilta. Kontin asetukset näkyvät agentille vain luku -tilassa.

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

## Dev Container -ominaisuudet

Kontissa on valmiiksi asennettuna:
- Claude Code
- Mistral Vibe

## Kokeile

Pyydä Claudea tai Mistral Vibeä luomaan peli:

```
Luo ristinolla-peli project-kansioon ja porttiin 3000
```

Onnea ohjelmointiin 🤖
