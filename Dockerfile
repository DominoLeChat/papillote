# ════════════════════════════════════════════════════════════════════════════
#  Papillote : une seule image (application web + CUPS + AirPrint)
# ════════════════════════════════════════════════════════════════════════════
FROM python:3.12-slim-bookworm
ARG ENABLE_AI=true

LABEL org.opencontainers.image.source="https://github.com/DominoLeChat/papillote" \
      org.opencontainers.image.description="Papillote : recettes et images sur imprimantes thermiques" \
      org.opencontainers.image.licenses=""

# CUPS + filtres PDF (AirPrint), Avahi (Bonjour), poppler pour notre filtre,
# pilotes d'étiqueteuses courantes (Dymo, Brother P-touch/QL)
RUN apt-get update && apt-get install -y --no-install-recommends \
        cups cups-client cups-filters ghostscript poppler-utils \
        avahi-daemon dbus libnss-mdns \
        printer-driver-dymo printer-driver-ptouch \
        libglib2.0-0 fonts-dejavu-core usbutils \
    && rm -rf /var/lib/apt/lists/*

COPY webapp/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
# Détourage IA optionnel (ajoute ~800 Mo à l'image)
RUN if [ "$ENABLE_AI" = "true" ]; then pip install --no-cache-dir rembg onnxruntime; fi

WORKDIR /app
COPY webapp/ /app/
COPY docker/papillote-filtre /usr/lib/cups/filter/papillote-filtre
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod 755 /usr/lib/cups/filter/papillote-filtre /entrypoint.sh \
    && chmod -R a+rX /app

ENV DATA_DIR=/data PORT=8080 PYTHONUNBUFFERED=1 U2NET_HOME=/data/models \
    PAPILLOTE_PPD_DIR=/data/ppd
# Version de l'image (commit), pour la recherche de mises à jour
ARG PAPILLOTE_VERSION=""
ARG PAPILLOTE_DATE=""
ENV PAPILLOTE_VERSION=${PAPILLOTE_VERSION} PAPILLOTE_DATE=${PAPILLOTE_DATE}
VOLUME /data
EXPOSE 8080 631
HEALTHCHECK --interval=1m --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8080\")}/api/sante',timeout=4)"
ENTRYPOINT ["/entrypoint.sh"]
