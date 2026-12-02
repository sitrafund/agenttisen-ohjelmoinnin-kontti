#!/usr/bin/env bash
# Verkon suojakerrosten alustus. Aja kerran terminaalissa ennen kontin avaamista:
#   bash .devcontainer/verkon-suojakerrokset/alusta.sh
# VS Code ajaa ennen kontin käynnistystä tarkistuksen, joka ei kysy mitään:
#   bash .devcontainer/verkon-suojakerrokset/alusta.sh --tarkista
set -euo pipefail

# Asetukset tallennetaan projektin sisälle Portieerin ja Reitittäjän kansioihin.
# Agentti ei näe näitä kansioita, eikä .env-tiedostoja viedä versionhallintaan.
HAKEMISTO=$(cd "$(dirname "$0")" && pwd)
PROJEKTI=$(basename "$(cd "$HAKEMISTO/../.." && pwd)")
PORTIEERI_ENV="$HAKEMISTO/portieeri/.env"
REITITTAJA_ENV="$HAKEMISTO/reitittaja/.env"
# Compose lukee projektin nimen ja työtilan kansion tästä tiedostosta.
COMPOSE_ENV="$HAKEMISTO/.env"
VAIHEIDEN_NIMET=("FluffyChat" "Oma tili" "Portieerin tili" "Yhdistäminen" "Tallennus")
VAIHEITA=${#VAIHEIDEN_NIMET[@]}

# Uudet tiedostot ja kansiot vain käyttäjän luettaviksi.
umask 077

# --- Värit ja tulostus ---------------------------------------------------
# Värit vain terminaalissa, ja ne voi kytkeä pois muuttujalla NO_COLOR.
if [[ -t 1 && -z ${NO_COLOR-} ]]; then
    LIHAVA=$'\033[1m' HIMMEA=$'\033[2m' NOLLAA=$'\033[0m'
    SYAANI=$'\033[36m' VIHREA=$'\033[32m' KELTAINEN=$'\033[33m' PUNAINEN=$'\033[31m'
else
    LIHAVA="" HIMMEA="" NOLLAA="" SYAANI="" VIHREA="" KELTAINEN="" PUNAINEN=""
fi

VIIVA=$(printf '━%.0s' {1..72})
NAYTETTY=0

# Kehystetty otsikko erottaa vaiheet selvästi toisistaan.
otsikko() {
    printf '\n%s%s%s\n' "$SYAANI" "$VIIVA" "$NOLLAA"
    printf '%s  %s%s\n' "$LIHAVA$SYAANI" "$1" "$NOLLAA"
    printf '%s%s%s\n\n' "$SYAANI" "$VIIVA" "$NOLLAA"
}
# Tyhjentää näkyvän ruudun, mutta ei vierityshistoriaa. Vain terminaalissa.
tyhjenna() {
    if [[ -t 1 ]]; then
        printf '\033[H\033[2J'
    fi
}

# Uuden vaiheen ruutu: otsikko ja edistymisrivi.
# Jos edellinen vaihe päättyi onnistumisviestiin, odotetaan hetki, jotta sen ehtii lukea.
vaihe() {
    local nro=$1 i=1 nimi
    if [[ $NAYTETTY == 1 && -t 1 ]]; then
        sleep 1
    fi
    NAYTETTY=0
    tyhjenna
    printf '%s%s%s\n' "$SYAANI" "$VIIVA" "$NOLLAA"
    printf '%s  Vaihe %s/%s · %s%s\n' "$LIHAVA$SYAANI" "$nro" "$VAIHEITA" "$2" "$NOLLAA"
    printf '%s%s%s\n' "$SYAANI" "$VIIVA" "$NOLLAA"
    printf ' '
    for nimi in "${VAIHEIDEN_NIMET[@]}"; do
        if ((i < nro)); then
            printf ' %s✓ %s%s ' "$VIHREA" "$nimi" "$NOLLAA"
        elif ((i == nro)); then
            printf ' %s● %s%s ' "$LIHAVA" "$nimi" "$NOLLAA"
        else
            printf ' %s○ %s%s ' "$HIMMEA" "$nimi" "$NOLLAA"
        fi
        i=$((i + 1))
    done
    printf '\n\n'
}
alaotsikko() { printf '\n%s%s%s\n' "$LIHAVA$SYAANI" "$1" "$NOLLAA"; }
ohje() { printf '  %s\n' "$1"; }

# Käyttäjän tehtävä. Lisäargumentit tulostetaan jatkoriveinä samalla värillä.
toimi() {
    printf '  %s➜ %s%s\n' "$KELTAINEN" "$1" "$NOLLAA"
    shift
    local rivi
    for rivi in "$@"; do
        printf '  %s  %s%s\n' "$KELTAINEN" "$rivi" "$NOLLAA"
    done
}
onnistui() {
    printf '  %s✓ %s%s\n' "$VIHREA" "$1" "$NOLLAA"
    NAYTETTY=1
}
virhe() { printf '  %s✗ %s%s\n' "$PUNAINEN" "$1" "$NOLLAA"; }
varoitus() { printf '  %s⚠ %s%s\n' "$LIHAVA$PUNAINEN" "$1" "$NOLLAA"; }
jatka() { read -rp "  ${HIMMEA}Paina Enter, kun olet valmis.${NOLLAA} " _; }

# --- Apufunktiot ---------------------------------------------------------
# Lainausmerkit ja kenoviivat turvallisiksi JSONiin.
json() {
    local s=$1
    s=${s//\\/\\\\}
    s=${s//\"/\\\"}
    printf '%s' "$s"
}

# Matrix-tunnusten erikoismerkit turvallisiksi URL-polkuun.
url() {
    printf '%s' "$1" | sed 's/!/%21/g; s/@/%40/g; s/:/%3A/g; s/\$/%24/g'
}

# Poimii JSON-vastauksesta kentän arvon: kentta nimi "$vastaus"
kentta() {
    tr -d '\n' <<<"$2" | sed -n "s/.*\"$1\" *: *\"\([^\"]*\)\".*/\1/p"
}

# Poimii palvelimen tiedoista nimenomaan m.homeserver-osoitteen.
# Tiedoissa voi olla muitakin base_url-kenttiä, esimerkiksi tunnistuspalvelimen.
palvelimen_osoite() {
    tr -d '\n' <<<"$1" |
        sed -n 's/.*"m\.homeserver" *: *{[^}]*"base_url" *: *"\([^"]*\)".*/\1/p'
}

# Matrix-kutsu. Tunniste välitetään curlille syötteenä, jotta se ei näy prosessilistassa.
matrix() {
    local metodi=$1 polku=$2 data=${3-}
    local args=(-s -X "$metodi" "$HS$polku")
    if [[ -n $data ]]; then
        args+=(-H "Content-Type: application/json" -d "$data")
    fi
    printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -K - "${args[@]}"
}

# Oma tunnus. Pelkkä käyttäjänimi täydennetään muotoon @nimi:palvelin.
kysy_oma_id() {
    read -rp "  Oma käyttäjänimesi (esim. nimi tai @nimi:$PALVELIN): " OMA_ID
    OMA_ID=$(printf '%s' "$OMA_ID" | tr '[:upper:]' '[:lower:]')
    [[ $OMA_ID == @* ]] || OMA_ID="@$OMA_ID"
    [[ $OMA_ID == *:* ]] || OMA_ID="$OMA_ID:$PALVELIN"
    OMA_NIMI=${OMA_ID#@}
    OMA_NIMI=${OMA_NIMI%%:*}
}

# Reitittäjän toimintaa kuvaava kaavio.
reitittajan_kaavio() {
    cat <<'KAAVIO'

  ┌────────────────┐   ┌────────────┐   ┌─────────────┐
  │ Agentin kontti │──▶│ Reitittäjä │──▶│ API-palvelu │
  └────────────────┘   └─────┬──────┘   └─────────────┘
                             │
                      ┌──────┴──────┐
                      │ API-avaimet │
                      └─────────────┘

KAAVIO
}

# Portieerin toimintaa kuvaava kaavio.
portieerin_kaavio() {
    cat <<'KAAVIO'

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

KAAVIO
}

# Reitittäjän asetustiedosto luodaan tyhjänä, jos sitä ei vielä ole.
varmista_reitittaja() {
    [[ -f $REITITTAJA_ENV ]] || : >"$REITITTAJA_ENV"
}

# Palauttaa onnistumisen, jos asetukset ovat olemassa ja täydelliset.
asetukset_kunnossa() {
    [[ -f $PORTIEERI_ENV && -f $REITITTAJA_ENV ]] || return 1
    case $(sed -n 's/^PORTIEERI_KAYTOSSA=//p' "$PORTIEERI_ENV") in
    0) return 0 ;;
    1) grep -q '^MATRIX_ACCESS_TOKEN=.' "$PORTIEERI_ENV" &&
        grep -q '^MATRIX_ROOM_ID=.' "$PORTIEERI_ENV" ;;
    *) return 1 ;;
    esac
}

# Kirjoittaa Composelle projektin nimen ja työtilan kansion. Tiedosto
# kirjoitetaan joka kerta, joten se pysyy oikeana, vaikka kansio nimettäisiin
# uudelleen. Compose-projektin nimessä saa olla vain pieniä kirjaimia,
# numeroita sekä merkit - ja _.
kirjoita_compose_env() {
    local nimi
    nimi=$(printf '%s' "$PROJEKTI" | tr '[:upper:]' '[:lower:]' |
        sed 's/[^a-z0-9_-]/-/g; s/--*/-/g; s/^[^a-z0-9]*//')
    {
        echo "# alusta.sh kirjoittaa tämän tiedoston automaattisesti. Ei salaisuuksia."
        printf 'PROJEKTI=%s-suojattu\n' "${nimi:-projekti}"
        printf 'PROJEKTIN_NIMI=%s\n' "${nimi:-projekti}"
        printf "TYOTILA='%s'\n" "$PROJEKTI"
    } >"$COMPOSE_ENV"
}
kirjoita_compose_env

# --- Tarkistustila --------------------------------------------------------
case ${1-} in
"") ;;
--tarkista)
    if asetukset_kunnossa; then
        exit 0
    fi
    otsikko "Verkon suojakerroksia ei ole vielä alustettu"
    toimi "Aja projektikansiossa Macin tai Linuxin terminaalissa:" \
        "bash .devcontainer/verkon-suojakerrokset/alusta.sh"
    toimi "Valitse sen jälkeen VS Codessa uudelleen Reopen in Container."
    echo
    exit 1
    ;;
*)
    echo "Käyttö: bash alusta.sh [--tarkista]"
    exit 2
    ;;
esac

command -v curl >/dev/null || { virhe "curl puuttuu. Asenna se ja aja skripti uudelleen."; exit 1; }

# --- Aloitus -------------------------------------------------------------
tyhjenna
otsikko "Verkon suojakerrokset · alustus"
ohje "Kontti suojaa ympäristöäsi kahdella kerroksella:"
ohje "• Reitittäjä pitää API-avaimet piilossa agentin kontilta. Se on aina käytössä."
ohje "• Portieeri rajoittaa agentin kontin verkkoyhteyksiä. Se on valinnainen."

alaotsikko "Näin Reitittäjä toimii"
reitittajan_kaavio
ohje "1. Agentin kontista lähtee API-kutsu Reitittäjälle ilman avainta."
ohje "2. Reitittäjä lisää kutsuun oikean API-avaimen."
ohje "3. Kutsu jatkaa API-palveluun, ja vastaus palaa konttiin."
ohje "4. Avain ei näy kontissa missään vaiheessa."
echo
jatka

tyhjenna
otsikko "Näin Portieeri toimii"
ohje "Portieeri rajoittaa agentin kontin verkkoyhteyksiä. Se on valinnainen."
portieerin_kaavio
ohje "1. Agentin kontista yritetään ottaa yhteyttä johonkin verkkopalveluun."
ohje "2. Portieeri tarkistaa säännöistä, onko osoite sallittu vai estetty."
ohje "3. Sallittu yhteys jatkuu verkkopalveluun. Estetty pysähtyy Portieeriin."
ohje "4. Uudesta osoitteesta Portieeri kysyy puhelimeesi:"
ohje "   Salli 24h, Salli aina tai Estä."
ohje "5. Vastauksesi tallentuu sääntöihin, eikä samaa osoitetta kysytä uudelleen."
ohje "   Esto on voimassa, kunnes poistat sen."

if [[ -f $PORTIEERI_ENV ]]; then
    echo
    varoitus "Asetukset ovat jo olemassa."
    ohje "Jos korvaat ne, nykyinen Portieeri kirjataan ulos ja alustus tehdään alusta."
    read -rp "  ${LIHAVA}${PUNAINEN}Korvataanko asetukset? (k/E)${NOLLAA} " vastaus
    [[ $vastaus == [kK] ]] || exit 0
    # Vanha botin laite kirjataan ulos, jotta tilille ei jää ylimääräisiä laitteita.
    HS=$(sed -n 's/^MATRIX_HOMESERVER=//p' "$PORTIEERI_ENV")
    TOKEN=$(sed -n 's/^MATRIX_ACCESS_TOKEN=//p' "$PORTIEERI_ENV")
    if [[ -n $HS && -n $TOKEN ]]; then
        matrix POST /_matrix/client/v3/logout '{}' >/dev/null || true
    fi
fi

echo
read -rp "  Otetaanko Portieeri käyttöön? (K/e) " vastaus
if [[ $vastaus == [eE] ]]; then
    printf 'PORTIEERI_KAYTOSSA=0\n' >"$PORTIEERI_ENV"
    varmista_reitittaja
    tyhjenna
    otsikko "Valmis!"
    ohje "Portieeri ei ole käytössä, joten agentin kontista voi ottaa yhteyttä"
    ohje "mihin tahansa osoitteeseen. Voit ottaa Portieerin käyttöön myöhemmin"
    ohje "ajamalla tämän skriptin uudelleen."
    echo
    toimi "Avaa projekti VS Codessa ja valitse" \
        "Reopen in Container → Verkon suojakerrokset."
    echo
    exit 0
fi

# --- Vaihe 1 -------------------------------------------------------------
vaihe 1 "Asenna FluffyChat puhelimeen"
ohje "FluffyChat on Matrix-viestisovellus. Sillä hyväksyt agentin kontin"
ohje "yhteyspyynnöt."
echo
toimi "Hae sovelluskaupasta FluffyChat ja asenna se." \
    "iPhone: App Store, Android: Google Play"
echo
jatka

# --- Vaihe 2 -------------------------------------------------------------
vaihe 2 "Luo itsellesi Matrix-tili"
ohje "Matrix-tili luodaan jollekin Matrix-palvelimelle. Suosittelemme matrix.orgia."
ohje "Jos sinulla on jo Matrix-tili, voit käyttää sitä ja ohittaa tilin luonnin."
echo
toimi "Avaa FluffyChat ja luo uusi tili palvelimelle matrix.org."
toimi "Vahvista sähköpostiosoitteesi, jos palvelin pyytää sitä."
toimi "Jos FluffyChat ehdottaa keskustelujen varmuuskopiota, ota se käyttöön" \
    "ja tallenna palautusavain turvalliseen paikkaan."
echo
jatka
echo
read -rp "  Mille palvelimelle loit tilin? [matrix.org] " PALVELIN
PALVELIN=${PALVELIN:-matrix.org}
HS=$(palvelimen_osoite "$(curl -s "https://$PALVELIN/.well-known/matrix/client" || true)")
HS=${HS:-https://$PALVELIN}
HS=${HS%/}
if ! curl -sf "$HS/_matrix/client/versions" >/dev/null; then
    virhe "Palvelimeen $HS ei saatu yhteyttä. Tarkista nimi ja verkkoyhteys."
    exit 1
fi
onnistui "Palvelin löytyi: $HS"
kysy_oma_id
onnistui "Tunnuksesi on $OMA_ID"

# --- Vaihe 3 -------------------------------------------------------------
vaihe 3 "Luo Portieerille oma tili"
ohje "Portieeri tarvitsee oman tilin, jotta se voi lähettää sinulle kyselyjä."
ohje "Luo tili palvelimen tilisivulla, älä Elementissä tai FluffyChatissa."
ohje "Sovellukset luovat tilille omat salausavaimet, jotka pitäisi myöhemmin"
ohje "nollata."
echo
if [[ $PALVELIN == matrix.org ]]; then
    toimi "Avaa selaimessa yksityinen ikkuna ja mene osoitteeseen" \
        "https://account.matrix.org/register"
else
    toimi "Avaa selaimessa yksityinen ikkuna ja mene palvelimen $PALVELIN" \
        "rekisteröintisivulle."
fi
toimi "Valitse käyttäjänimeksi $OMA_NIMI-portieeri."
toimi "Jos sama sähköpostiosoite ei kelpaa toiseen kertaan, kokeile muotoa" \
    "nimi+portieeri@esimerkki.fi (moni sähköpostipalvelu tukee tätä)."
toimi "Kirjoita salasana muistiin ja kirjaudu ulos tilisivulta."
echo
jatka
echo
while true; do
    read -rp "  Portieerin käyttäjänimi [$OMA_NIMI-portieeri]: " BOT
    BOT=${BOT:-$OMA_NIMI-portieeri}
    read -rsp "  Portieerin salasana (ei näy kirjoitettaessa): " SALASANA
    echo
    VASTAUS=$(printf '{"type":"m.login.password","identifier":{"type":"m.id.user","user":"%s"},"password":"%s","initial_device_display_name":"Portieeri · %s"}' \
        "$(json "$BOT")" "$(json "$SALASANA")" "$(json "$PROJEKTI")" |
        curl -s -X POST "$HS/_matrix/client/v3/login" -H "Content-Type: application/json" --data @-)
    TOKEN=$(kentta access_token "$VASTAUS")
    [[ -n $TOKEN ]] && break
    virhe "Kirjautuminen epäonnistui: $(kentta error "$VASTAUS"). Yritä uudelleen."
done
unset SALASANA
BOT_ID=$(kentta user_id "$VASTAUS")
LAITE=$(kentta device_id "$VASTAUS")
onnistui "Portieeri kirjautui tunnuksella $BOT_ID"

# Näyttönimi asetetaan sekä tilille että myöhemmin keskusteluun. Keskustelukohtainen
# nimi pitää kunkin projektin nimen ennallaan, vaikka sama botti olisi monessa projektissa.
read -rp "  Portieerin näyttönimi FluffyChatissa [Portieeri]: " NAYTTONIMI
NAYTTONIMI=${NAYTTONIMI:-Portieeri}
matrix PUT "/_matrix/client/v3/profile/$(url "$BOT_ID")/displayname" \
    "$(printf '{"displayname":"%s"}' "$(json "$NAYTTONIMI")")" >/dev/null || true
onnistui "Portieeri näkyy nimellä $NAYTTONIMI"

# Oma tunnus tarkistetaan vasta nyt, koska tarkistukseen tarvitaan botin tunniste.
while true; do
    if [[ $OMA_ID == "$BOT_ID" ]]; then
        virhe "Tämä on Portieerin tunnus. Anna oma tunnuksesi."
        kysy_oma_id
        continue
    fi
    if ! matrix GET "/_matrix/client/v3/profile/$(url "$OMA_ID")" | grep -q '"errcode"'; then
        break
    fi
    read -rp "  Tunnusta $OMA_ID ei voitu tarkistaa. Käytetäänkö sitä silti? (k/E) " vastaus
    [[ $vastaus == [kK] ]] && break
    kysy_oma_id
done

# --- Vaihe 4 -------------------------------------------------------------
vaihe 4 "Yhdistä Portieeri puhelimeesi"
OLETUSNIMI="Portieeri · $PROJEKTI"
read -rp "  Keskustelun nimi FluffyChatissa [$OLETUSNIMI]: " KESKUSTELU
KESKUSTELU=${KESKUSTELU:-$OLETUSNIMI}
DATA=$(printf '{"name":"%s","preset":"private_chat","is_direct":true,"invite":["%s"],"initial_state":[{"type":"m.room.encryption","state_key":"","content":{"algorithm":"m.megolm.v1.aes-sha2"}}]}' \
    "$(json "$KESKUSTELU")" "$(json "$OMA_ID")")
VASTAUS=$(matrix POST /_matrix/client/v3/createRoom "$DATA")
HUONE=$(kentta room_id "$VASTAUS")
if [[ -z $HUONE ]]; then
    virhe "Keskustelun luonti epäonnistui: $(kentta error "$VASTAUS")"
    exit 1
fi
matrix PUT "/_matrix/client/v3/rooms/$(url "$HUONE")/state/m.room.member/$(url "$BOT_ID")" \
    "$(printf '{"membership":"join","displayname":"%s"}' "$(json "$NAYTTONIMI")")" >/dev/null || true
onnistui "Salattu keskustelu luotu."
echo
toimi "Avaa FluffyChat. Sinulle on tullut kutsu keskusteluun $KESKUSTELU." \
    "Hyväksy kutsu."
echo
printf '  %sOdotetaan hyväksyntää%s' "$HIMMEA" "$NOLLAA"
while true; do
    for _ in $(seq 1 100); do
        if matrix GET "/_matrix/client/v3/rooms/$(url "$HUONE")/joined_members" | grep -qF "\"$OMA_ID\""; then
            break 2
        fi
        printf '.'
        sleep 3
    done
    echo
    read -rp "  Kutsua ei ole vielä hyväksytty. Odotetaanko lisää? (K/e) " vastaus
    if [[ $vastaus == [eE] ]]; then
        ohje "Voit hyväksyä kutsun myöhemmin FluffyChatissa."
        break
    fi
    printf '  %sOdotetaan hyväksyntää%s' "$HIMMEA" "$NOLLAA"
done
echo
onnistui "Portieeri on yhdistetty puhelimeesi."

# --- Vaihe 5 -------------------------------------------------------------
vaihe 5 "Tallennetaan asetukset"
{
    printf 'PORTIEERI_KAYTOSSA=1\n'
    printf 'MATRIX_HOMESERVER=%s\n' "$HS"
    printf 'MATRIX_USER_ID=%s\n' "$BOT_ID"
    printf 'MATRIX_DEVICE_ID=%s\n' "$LAITE"
    printf 'MATRIX_ACCESS_TOKEN=%s\n' "$TOKEN"
    printf 'MATRIX_ROOM_ID=%s\n' "$HUONE"
    printf 'MATRIX_OWNER_ID=%s\n' "$OMA_ID"
} >"$PORTIEERI_ENV"
varmista_reitittaja
onnistui "Asetukset tallennettu tiedostoihin portieeri/.env ja reitittaja/.env."
ohje "Vain sinä voit lukea ne. Ne eivät näy agentin kontissa eivätkä päädy"
ohje "versionhallintaan."

otsikko "Valmis!"
ohje "Kun avaat kontin, FluffyChatiin tulee viesti \"Kaikki valmista!\"."
echo
toimi "Avaa projekti VS Codessa ja valitse" \
    "Reopen in Container → Verkon suojakerrokset."
echo