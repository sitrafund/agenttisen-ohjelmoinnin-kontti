# Reitittäjä

> **Tulossa.** Reitittäjä ei vielä tee mitään. Kontti käynnistyy, mutta jää vain odottamaan. Tämä kansio ja asetustiedosto ovat valmiina tulevaa toteutusta varten.

Reitittäjä pitää API-avaimet piilossa agentin kontilta. Agentti lähettää API-kutsun Reitittäjälle ilman avainta, ja Reitittäjä lisää siihen oikean avaimen.

```
  ┌────────────────┐   ┌────────────┐   ┌─────────────┐
  │ Agentin kontti │──▶│ Reitittäjä │──▶│ API-palvelu │
  └────────────────┘   └─────┬──────┘   └─────────────┘
                             │
                      ┌──────┴──────┐
                      │ API-avaimet │
                      └─────────────┘
```

1. Agentin kontista lähtee API-kutsu Reitittäjälle ilman avainta.
2. Reitittäjä lisää kutsuun oikean API-avaimen.
3. Kutsu jatkaa API-palveluun, ja vastaus palaa konttiin.
4. Avain ei näy kontissa missään vaiheessa.

## Tiedostot

| Tiedosto | Tehtävä |
|---|---|
| `Dockerfile` | Kontin image. Toistaiseksi vain odottaa |
| `.env` | API-avaimet. `alusta.sh` luo sen tyhjänä. Ei versionhallinnassa |

Agentti ei näe tätä kansiota: `docker-compose.yml` piilottaa sen agentin kontista. Agentin kontti tavoittaa Reitittäjän osoitteella `reitittaja`, ja liikenne sinne ohittaa Portieerin (`NO_PROXY`).
