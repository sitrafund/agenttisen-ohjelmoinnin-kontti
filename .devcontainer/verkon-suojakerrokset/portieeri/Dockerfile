# Portieeri: Squid välittää agentin liikenteen. Python tarvitaan
# tarkistimelle ja Matrix-botille.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends squid \
    && rm -rf /var/lib/apt/lists/*

# Matrix-kirjasto salaustuella (vodozemac) ja aikavyöhyketiedot sääntöjen
# voimassaoloaikoja varten. Kevyessä imagessa niitä ei välttämättä ole.
RUN pip install --no-cache-dir "matrix-nio[e2e]==0.26.0" tzdata

COPY squid.conf /etc/squid/squid.conf
COPY kaynnista.sh tarkistin.py saannot.py botti.py vahvistus.py /usr/local/bin/
RUN chmod +x /usr/local/bin/kaynnista.sh /usr/local/bin/tarkistin.py /usr/local/bin/botti.py

EXPOSE 3128
CMD ["/usr/local/bin/kaynnista.sh"]