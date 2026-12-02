# Reitittäjä: vain Pythonin standardikirjasto. Asetukset ja salaisuudet
# liitetään kansioon /etc/reitittaja (docker-compose.yml).
FROM python:3.12-slim

COPY reitittaja.py /usr/local/bin/

EXPOSE 8080
CMD ["python3", "-u", "/usr/local/bin/reitittaja.py"]
