#!/bin/sh
# Portieerin käynnistys.
set -eu

# Tarkistin toimii Squidin käyttäjän (proxy) oikeuksilla ja tarvitsee
# kirjoitusoikeuden hyväksyntäpyyntöihin.
# Vain pyynnöt-kansio: /var/lib/portieeri on hostin kansio, eikä sen muiden
# tiedostojen omistajaa saa muuttaa rekursiivisesti.
mkdir -p /var/lib/portieeri/pyynnot
chown proxy:proxy /var/lib/portieeri/pyynnot

# Squidin estolista muodostetaan sääntötiedostoista ennen käynnistystä.
# Botti päivittää listan, kun sääntöjä muutetaan.
python3 /usr/local/bin/tarkistin.py --verkot

# Squid luopuu käynnistyttyään pääkäyttäjän oikeuksista eikä voi kirjoittaa
# suoraan kontin lokiin. Pääsyloki ja Squidin oma loki, johon myös
# tarkistimen ilmoitukset menevät, välitetään sinne tail-komennolla.
tail -q -F -n 0 /var/log/squid/access.log /var/log/squid/cache.log 2>/dev/null &

# Matrix-botti taustalle, kun Portieeri on käytössä. Botti toimii
# pääkäyttäjänä, jotta se voi kirjoittaa sääntötiedostoon myös Linuxissa ja
# WSL:ssä niin, että tiedosto pysyy koneen käyttäjän omistuksessa.
# Botti käynnistetään uudelleen, jos se pysähtyy.
if [ "${PORTIEERI_KAYTOSSA:-0}" = 1 ]; then
    (
        while true; do
            python3 /usr/local/bin/botti.py || true
            echo "botti: pysähtyi, käynnistetään uudelleen 10 sekunnin kuluttua"
            sleep 10
        done
    ) &
fi

# Äkillisesti pysäytetystä kontista voi jäädä vanha PID-tiedosto,
# joka estäisi Squidin käynnistymisen.
rm -f /run/squid.pid

# Squid etualalle.
exec squid -N