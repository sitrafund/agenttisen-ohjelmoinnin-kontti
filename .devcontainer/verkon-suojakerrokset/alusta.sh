#!/usr/bin/env bash
# Verkon suojakerrosten alustus. Aja kerran terminaalissa ennen kontin avaamista:
#   bash .devcontainer/verkon-suojakerrokset/alusta.sh
# VS Code ajaa ennen kontin käynnistystä tarkistuksen, joka ei kysy mitään:
#   bash .devcontainer/verkon-suojakerrokset/alusta.sh --tarkista
# Avointa lähdekoodia (MIT, ks. LICENSE). Toimitetaan sellaisenaan ilman takuuta
# ja tukea. Tekijät eivät vastaa käytöstä aiheutuvista vahingoista (ks. README.md).
set -euo pipefail

# Asetukset tallennetaan projektin sisälle Portieerin ja Reitittäjän kansioihin.
# Agentti ei näe näitä kansioita, eikä .env-tiedostoja viedä versionhallintaan.
HAKEMISTO=$(cd "$(dirname "$0")" && pwd)
PROJEKTI=$(basename "$(cd "$HAKEMISTO/../.." && pwd)")
PORTIEERI_ENV="$HAKEMISTO/portieeri/.env"
PORTIEERI_DATA="$HAKEMISTO/portieeri/data"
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

# Arvo menee portieeri/.env:iin lainaamatta, joten Compose ei saa tulkita sitä.
# Kielletty: tyhjä, välilyönti, $, lainausmerkit, kenoviiva ja #.
kelpaa_arvo() {
    case $1 in
    '' | *[[:space:]]* | *'$'* | *\'* | *\"* | *\\* | *'#'*) return 1 ;;
    esac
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
# Näyttää latausanimaation, kun komento odottaa palvelinta. Komennon tulos menee
# stdoutiin kuten ennen. Animaatio menee stderr:iin, joten kaapattu tulos ei sotkeydu.
odota() {
    local teksti=$1 tulos tila i=0 status
    local kehykset=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏)
    shift
    if [[ ! -t 2 ]]; then
        "$@"
        return
    fi
    tulos=$(mktemp)
    tila=$(mktemp)
    ("$@" >"$tulos" && echo 0 >"$tila" || echo $? >"$tila") &
    # Animaatio näkyy vähintään sekunnin, ettei näkymä vilku, kun vastaus tulee nopeasti.
    while [[ ! -s $tila ]] || (( i < 10 )); do
        printf '\r  %s %s' "${kehykset[i % ${#kehykset[@]}]}" "$teksti" >&2
        i=$((i + 1))
        sleep 0.1
    done
    status=$(cat "$tila")
    printf '\r\033[K' >&2
    cat "$tulos"
    rm -f "$tulos" "$tila"
    return "$status"
}

# Kirjautuu Portieerin tilille. Argumentit: käyttäjä ja salasana.
kirjaudu_botti() {
    printf '{"type":"m.login.password","identifier":{"type":"m.id.user","user":"%s"},"password":"%s","initial_device_display_name":"Portieeri · %s"}' \
        "$(json "$1")" "$(json "$2")" "$(json "$PROJEKTI")" |
        curl -s -X POST "$HS/_matrix/client/v3/login" -H "Content-Type: application/json" --data @-
}

# Palvelinkutsu animaatiolla. Varsinainen kutsu on matrix_suora.
matrix() { odota "Odotetaan palvelinta" matrix_suora "$@"; }

matrix_suora() {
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

# Reitittäjän salaisuudet luodaan pohjasta, jos tiedostoa ei vielä ole.
varmista_reitittaja() {
    [[ -f $REITITTAJA_ENV ]] || cat >"$REITITTAJA_ENV" <<'POHJA'
# Reitittäjän salaisuudet. Agentti ei näe tätä tiedostoa.
# Lisää arvo yhtäsuuruusmerkin perään. Tyhjä arvo tarkoittaa, ettei
# salaisuutta ole asetettu. Ohje: reitittaja/README.md

# Mistral Vibe: https://console.mistral.ai/api-keys
MISTRAL_API_KEY=

# git pull ja push sekä GitHubin rajapinta. Fine-grained token, rajattu
# projektin repoihin: https://github.com/settings/personal-access-tokens
GITHUB_TOKEN=
POHJA
}

# Kirjoittaa salaisuuden reitittaja/.env-tiedostoon: korvaa rivin NIMI= tai
# lisää sen loppuun. Arvo välitetään ympäristömuuttujana, jotta sen merkit
# eivät sotke awkia eikä arvo näy prosessilistassa.
tallenna_salaisuus() {
    local tilapainen
    tilapainen=$(mktemp "$REITITTAJA_ENV.XXXXXX")
    ARVO=$2 awk -v nimi="$1" '
        BEGIN { rivi = nimi "=" ENVIRON["ARVO"] }
        index($0, nimi "=") == 1 { print rivi; loytyi = 1; next }
        { print }
        END { if (!loytyi) print rivi }' "$REITITTAJA_ENV" >"$tilapainen"
    mv "$tilapainen" "$REITITTAJA_ENV"
}

# HTTP-tila kutsulle, jossa tunnus annetaan curlille syötteenä (ei prosessilistaan).
# tarkista_tunnus 'header = "Authorization: Bearer X"' osoite
tarkista_tunnus() {
    printf '%s\n' "$1" | curl -s -o /dev/null -w '%{http_code}' --max-time 15 -K - "$2" || true
}

# Projektin GitHub-repo muodossa omistaja/repo, jos origin on GitHubissa.
# Tyhjä, jos originia ei ole. sed -E toimii sekä Macilla että Linuxissa.
github_repo() {
    { git -C "$HAKEMISTO/../.." remote get-url origin 2>/dev/null || true; } |
        sed -nE 's#^(https://github\.com/|git@github\.com:)([^/]+/[^/]+)$#\2#p' |
        sed 's/\.git$//'
}

# Kysyy salaisuuden piilotettuna. Tyhjä vastaus ohittaa. Asettaa muuttujan UUSI.
kysy_salaisuus() {
    local nimi=$1 kuvaus=$2 vastaus
    UUSI=""
    if grep -q "^$nimi=." "$REITITTAJA_ENV"; then
        read -rp "  $kuvaus on jo tallennettu. Vaihdetaanko? (k/E) " vastaus
        [[ $vastaus == [kK] ]] || return 0
    fi
    read -rsp "  $kuvaus (liitä ja paina Enter, pelkkä Enter ohittaa): " UUSI
    echo
    UUSI=${UUSI//[[:space:]]/}
}

# Kysyy Reitittäjän salaisuudet ja tarkistaa ne. Kaikki on vapaaehtoista.
reitittajan_salaisuudet() {
    local tila repo
    varmista_reitittaja
    tyhjenna
    otsikko "Reitittäjän salaisuudet"
    ohje "Reitittäjä lisää nämä agentin kutsuihin. Agentti ei näe niitä."
    ohje "Voit ohittaa kunkin painamalla Enter ja lisätä sen myöhemmin ajamalla"
    ohje "tämän skriptin uudelleen tai kirjoittamalla sen tiedostoon reitittaja/.env."

    alaotsikko "Mistral Vibe"
    toimi "Luo API-avain: https://console.mistral.ai/api-keys"
    kysy_salaisuus MISTRAL_API_KEY "Mistralin API-avain"
    if [[ -n $UUSI ]]; then
        tila=$(odota "Tarkistetaan tunnusta" tarkista_tunnus "header =\"Authorization: Bearer $UUSI\"" \
            https://api.mistral.ai/v1/models)
        case $tila in
        200) onnistui "Avain toimii." ;;
        401) varoitus "Mistral ei hyväksynyt avainta. Tarkista, että kopioit sen kokonaan." ;;
        *) varoitus "Avainta ei voitu tarkistaa (tila ${tila:-ei yhteyttä})." ;;
        esac
        tallenna_salaisuus MISTRAL_API_KEY "$UUSI"
        onnistui "Mistralin avain tallennettu."
    fi

    alaotsikko "GitHub (git pull ja push)"
    repo=$(github_repo)
    toimi "Luo fine-grained token: https://github.com/settings/personal-access-tokens/new" \
        "• Resource owner: valitse tili tai organisaatio, jonka alla repo on" \
        "• Repository access: Only select repositories → valitse repo: ${repo:-projektin repo}" \
        "• Permissions: lisää Contents ja valitse Read and write." \
        "  Oletus on No access, ja silloin git antaa virheen 403." \
        "• Generate token ja kopioi token (alkaa github_pat_)."
    kysy_salaisuus GITHUB_TOKEN "GitHub-token"
    if [[ -n $UUSI ]]; then
        if [[ -n $repo ]]; then
            tila=$(odota "Tarkistetaan tunnusta" tarkista_tunnus "user =\"x-access-token:$UUSI\"" \
                "https://github.com/$repo.git/info/refs?service=git-upload-pack")
            case $tila in
            200) onnistui "Token pääsee repoon $repo." ;;
            401) varoitus "GitHub ei hyväksynyt tokenia. Tarkista, että kopioit sen kokonaan." ;;
            403 | 404)
                varoitus "Token ei pääse repoon $repo."
                ohje "Tarkista tokenin asetuksista, että repo on valittu ja Contents-oikeus"
                ohje "on Read and write. Tokenia ei tarvitse vaihtaa korjauksen jälkeen."
                ;;
            *) varoitus "Tokenia ei voitu tarkistaa (tila ${tila:-ei yhteyttä})." ;;
            esac
        fi
        tallenna_salaisuus GITHUB_TOKEN "$UUSI"
        onnistui "GitHub-token tallennettu."
    fi
    echo
    jatka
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

# Palauttaa onnistumisen, jos portieeri/.env on kopioitu toisesta projektista:
# tämän projektin botin tilaa (portieeri/data/avaimet) ei vielä ole, mutta
# botin laitteella on jo salausavaimet palvelimella. Laitteen avaimet ovat
# toisen projektin portieeri/data/-kansiossa, joten salaus ei toimisi.
# Epävarmassa tilanteessa (ei Dockeria, ei yhteyttä) palautetaan
# epäonnistuminen, jotta käynnistys ei esty turhaan.
portieeri_kopioitu() {
    local hs tunniste botti laite vastaus
    [[ $(sed -n 's/^PORTIEERI_KAYTOSSA=//p' "$PORTIEERI_ENV") == 1 ]] || return 1
    docker info >/dev/null 2>&1 || return 1
    [[ -e $PORTIEERI_DATA/avaimet ]] && return 1
    hs=$(sed -n 's/^MATRIX_HOMESERVER=//p' "$PORTIEERI_ENV")
    tunniste=$(sed -n 's/^MATRIX_ACCESS_TOKEN=//p' "$PORTIEERI_ENV")
    botti=$(sed -n 's/^MATRIX_USER_ID=//p' "$PORTIEERI_ENV")
    laite=$(sed -n 's/^MATRIX_DEVICE_ID=//p' "$PORTIEERI_ENV")
    [[ -n $hs && -n $laite ]] || return 1
    # Tunniste annetaan curlille syötteenä, jotta se ei näy prosessilistassa.
    vastaus=$(printf 'header = "Authorization: Bearer %s"\n' "$tunniste" |
        curl -s --max-time 10 -K - -X POST -H "Content-Type: application/json" \
            -d "$(printf '{"device_keys":{"%s":["%s"]}}' "$(json "$botti")" "$(json "$laite")")" \
            "$hs/_matrix/client/v3/keys/query" || true)
    [[ $vastaus == *"\"$laite\""* ]]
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

# Botin tila (avaimet, ristiinvahvistus) elää tässä kansiossa. Docker ei saa
# luoda sitä juurena, jotta käyttäjä voi kopioida ristiinvahvistuksen.
mkdir -p -m 700 "$PORTIEERI_DATA"

# Agentin työtila. Docker ei saa luoda sitä juurena.
mkdir -p -m 755 "$HAKEMISTO/../../project"

# --- Tarkistustila --------------------------------------------------------
case ${1-} in
"") ;;
--tarkista)
    if asetukset_kunnossa; then
        if portieeri_kopioitu; then
            otsikko "Portieerin asetukset on kopioitu toisesta projektista"
            virhe "Botin laite on jo käytössä toisessa projektissa, eikä salaus toimi"
            virhe "kahdessa projektissa yhtä aikaa."
            toimi "Poista tiedosto .devcontainer/verkon-suojakerrokset/portieeri/.env" \
                "ja aja projektikansiossa Macin tai Linuxin terminaalissa:" \
                "bash .devcontainer/verkon-suojakerrokset/alusta.sh"
            ohje "Kirjaudu samalla Portieerin tilillä. Alustus luo tälle projektille"
            ohje "oman laitteen ja uuden keskustelun. Reitittäjän avaimet säilyvät."
            echo
            exit 1
        fi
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
reitittajan_salaisuudet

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
    ohje "mihin tahansa internetin osoitteeseen. Paikallinen verkko ja oma koneesi"
    ohje "pysyvät estettyinä (saannot.txt:n estetyt IP-alueet). Voit ottaa Portieerin"
    ohje "käyttöön myöhemmin ajamalla tämän skriptin uudelleen."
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
HS=$(palvelimen_osoite "$(odota "Etsitään palvelinta" curl -s "https://$PALVELIN/.well-known/matrix/client" || true)")
HS=${HS:-https://$PALVELIN}
HS=${HS%/}
if [[ $HS != https://* ]]; then
    virhe "Palvelimen osoitteen pitää alkaa https://. Asetuksia ei tallennettu."
    exit 1
fi
if ! odota "Tarkistetaan palvelinta" curl -sf "$HS/_matrix/client/versions" >/dev/null; then
    virhe "Palvelimeen $HS ei saatu yhteyttä. Tarkista nimi ja verkkoyhteys."
    exit 1
fi
onnistui "Palvelin löytyi: $HS"
kysy_oma_id
onnistui "Tunnuksesi on $OMA_ID"

# Lukee syötteen piilotettuna. Jokainen merkki näkyy tähtenä. Enter päättää.
# Askelpalautin poistaa edellisen merkin. Tulos: PIILOTETTU.
lue_piilotettu() {
    local syote="" merkki
    while IFS= read -rsn1 merkki; do
        if [[ -z $merkki ]]; then break; fi
        if [[ $merkki == $'\177' || $merkki == $'\b' ]]; then
            if [[ -n $syote ]]; then
                syote=${syote%?}
                printf '\b \b'
            fi
            continue
        fi
        syote+=$merkki
        printf '*'
    done
    echo
    PIILOTETTU=$syote
}

# Ristiinvahvistuksen muoto: JSON-objekti, jossa ovat master, self_signing ja user_signing.
tarkista_ristiinvahvistus() {
    local s=$1
    [[ $s == \{*\} ]] || return 1
    [[ $s == *'"master"'* && $s == *'"self_signing"'* && $s == *'"user_signing"'* ]]
}

# Kysyy ristiinvahvistuksen sisällön ja tallentaa sen botin tilaan. Jos tiedosto on jo,
# sitä ei korvata. Ristiinvahvistus estää tilin identiteetin nollauspyynnön.
tuo_ristiinvahvistus() {
    local kohde="$PORTIEERI_DATA/ristiinvahvistus.json"
    mkdir -p -m 700 "$PORTIEERI_DATA"
    if [[ -e $kohde ]]; then
        onnistui "Ristiinvahvistus on jo tallennettu tähän projektiin."
        return
    fi
    echo
    ohje "Jos sama Portieerin tili on käytössä toisessa projektissa, liitä sen"
    printf '  %s%s%s-tiedoston sisältö. Ilman sitä\n' "$LIHAVA$KELTAINEN" "portieeri/data/ristiinvahvistus.json" "$NOLLAA"
    ohje "FluffyChat voi pyytää tilin identiteetin nollausta."
    ohje "Sisältö näkyy tähtinä. Enter ohittaa."
    printf '  Liitä sisältö: '
    lue_piilotettu
    if [[ -z $PIILOTETTU ]]; then
        varoitus "Ohitettiin. Kopioi tiedosto myöhemmin ennen kontin käynnistämistä."
        return
    fi
    if ! tarkista_ristiinvahvistus "$PIILOTETTU"; then
        virhe "Sisältö ei näytä ristiinvahvistukselta. Sen pitää alkaa { ja sisältää"
        virhe "kentät master, self_signing ja user_signing. Ajoa alusta.sh uudelleen."
        return
    fi
    ( umask 077; printf '%s\n' "$PIILOTETTU" >"$kohde" )
    PIILOTETTU=""
    onnistui "Ristiinvahvistus tallennettu."
}

# --- Vaihe 3 -------------------------------------------------------------
vaihe 3 "Luo Portieerille oma tili"
ohje "Portieeri tarvitsee oman tilin, jotta se voi lähettää sinulle kyselyjä."
echo
toimi "Jos sinulla on jo Portieerin tili toisesta projektista, ohita tilin luonti" \
    "ja kirjaudu alla samalla tilillä. Jokainen projekti saa tilille oman" \
    "laitteen ja oman keskustelun."
echo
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
    VASTAUS=$(odota "Kirjaudutaan Portieerin tilille" kirjaudu_botti "$BOT" "$SALASANA")
    TOKEN=$(kentta access_token "$VASTAUS")
    [[ -n $TOKEN ]] && break
    virhe "Kirjautuminen epäonnistui: $(kentta error "$VASTAUS"). Yritä uudelleen."
done
unset SALASANA
BOT_ID=$(kentta user_id "$VASTAUS")
LAITE=$(kentta device_id "$VASTAUS")
onnistui "Portieeri kirjautui tunnuksella $BOT_ID"
tuo_ristiinvahvistus

# Näyttönimi asetetaan sekä tilille että myöhemmin keskusteluun. Keskustelukohtainen
# nimi pitää kunkin projektin nimen ennallaan, vaikka sama botti olisi monessa projektissa.
# Oletuksena näytetään tilin nykyinen näyttönimi, jos sellainen on jo asetettu.
NYKYINEN_NIMI=$(kentta displayname "$(matrix GET "/_matrix/client/v3/profile/$(url "$BOT_ID")")")
read -rp "  Portieerin näyttönimi FluffyChatissa [${NYKYINEN_NIMI:-Portieeri}]: " NAYTTONIMI
NAYTTONIMI=${NAYTTONIMI:-${NYKYINEN_NIMI:-Portieeri}}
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
# Palvelin palauttaa nimen JSON-muodossa, jossa · on ·, joten vertailu tehdään siihen.
OLETUSNIMI_JSON="Portieeri \\u00b7 $PROJEKTI"
# Nuolilla ↑ ja ↓ valittava lista. Enter vahvistaa. Tulos: VALINTA (0-alkuinen).
# Ilman terminaalia kysytään numero.
valitse() {
    local n=${#VAIHTOEHDOT[@]} valittu=0 i avain rest
    if [[ ! -t 0 ]]; then
        for ((i = 0; i < n; i++)); do printf '  %d) %s\n' $((i + 1)) "${VAIHTOEHDOT[i]}"; done
        read -rp "  Valitse numero: " avain
        if [[ $avain =~ ^[0-9]+$ ]] && ((avain >= 1 && avain <= n)); then
            VALINTA=$((avain - 1))
            return
        fi
        virhe "Virheellinen valinta."
        exit 1
    fi
    ohje "Valitse nuolilla ↑ ↓ ja vahvista Enterillä."
    while true; do
        for ((i = 0; i < n; i++)); do
            if ((i == valittu)); then
                printf '  \033[7m> %s \033[0m\033[K\n' "${VAIHTOEHDOT[i]}"
            else
                printf '    %s\033[K\n' "${VAIHTOEHDOT[i]}"
            fi
        done
        IFS= read -rsn1 avain
        if [[ $avain == $'\e' ]]; then
            IFS= read -rsn2 -t 1 rest || true
            avain=$avain$rest
        fi
        case $avain in
        $'\e[A')
            if ((valittu > 0)); then valittu=$((valittu - 1)); fi
            ;;
        $'\e[B')
            if ((valittu < n - 1)); then valittu=$((valittu + 1)); fi
            ;;
        '') break ;;
        esac
        printf '\033[%dA' "$n"
    done
    VALINTA=$valittu
}

# Muuntaa palvelimen JSON-koodatut kirjaimet luettaviksi.
nayta_nimi() {
    local n=$1 pari
    for pari in $'\\u00b7 ·' $'\\u00e4 ä' $'\\u00f6 ö' $'\\u00e5 å' $'\\u00c4 Ä' $'\\u00d6 Ö' $'\\u00c5 Å'; do
        n=${n//"${pari%% *}"/"${pari#* }"}
    done
    printf '%s' "${n:-(nimetön)}"
}

# Kerätään keskustelut, joihin käyttäjä kuuluu. Oman projektin keskustelu on ensin.
KAIKKI_ID=()
KAIKKI_NIMI=()
for RID in $(matrix GET /_matrix/client/v3/joined_rooms | tr -d '\n' | grep -o '![^"]*' || true); do
    grep -qF "\"$OMA_ID\"" <<<"$(matrix GET "/_matrix/client/v3/rooms/$(url "$RID")/joined_members")" || continue
    KAIKKI_ID+=("$RID")
    KAIKKI_NIMI+=("$(kentta name "$(matrix GET "/_matrix/client/v3/rooms/$(url "$RID")/state/m.room.name")")")
done
JARJ=()
for ((i = 0; i < ${#KAIKKI_ID[@]}; i++)); do
    if [[ ${KAIKKI_NIMI[i]} == "$OLETUSNIMI_JSON" ]]; then JARJ+=("$i"); fi
done
for ((i = 0; i < ${#KAIKKI_ID[@]}; i++)); do
    if [[ ${KAIKKI_NIMI[i]} != "$OLETUSNIMI_JSON" ]]; then JARJ+=("$i"); fi
done
VAIHTOEHDOT=()
JARJ_ID=()
for ((k = 0; k < ${#JARJ[@]}; k++)); do
    i=${JARJ[k]}
    nimi=$(nayta_nimi "${KAIKKI_NIMI[i]}")
    if [[ ${KAIKKI_NIMI[i]} == "$OLETUSNIMI_JSON" ]]; then nimi="$nimi (tämä projekti)"; fi
    JARJ_ID+=("${KAIKKI_ID[i]}")
    VAIHTOEHDOT+=("$nimi")
done

HUONE=""
HUONENIMI=""
if ((${#VAIHTOEHDOT[@]} > 0)); then
    VAIHTOEHDOT+=("Luo uusi keskustelu")
    echo
    valitse
    if ((VALINTA < ${#JARJ_ID[@]})); then
        HUONE=${JARJ_ID[VALINTA]}
        HUONENIMI=${VAIHTOEHDOT[VALINTA]}
    fi
fi
if [[ -n $HUONE ]]; then
    onnistui "Käytetään keskustelua: $HUONENIMI"
else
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
fi
while true; do
    for _ in $(seq 1 100); do
        if matrix GET "/_matrix/client/v3/rooms/$(url "$HUONE")/joined_members" | grep -qF "\"$OMA_ID\""; then
            break 2
        fi
        odota "Odotetaan, että kutsu hyväksytään" sleep 3 >/dev/null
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
# Tarkistetaan ennen kirjoitusta, jotta virhe ei tyhjennä vanhoja asetuksia.
for arvo in "$HS" "$BOT_ID" "$LAITE" "$TOKEN" "$HUONE" "$OMA_ID"; do
    kelpaa_arvo "$arvo" || {
        virhe "Palvelimen tai tilin tiedoissa on merkki, jota asetuksissa ei hyväksytä. Asetuksia ei tallennettu."
        exit 1
    }
done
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