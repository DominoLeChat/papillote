FROM debian:bookworm-slim
LABEL org.opencontainers.image.source="https://github.com/DominoLeChat/papillote"

# cups-filters + ghostscript : chaîne PDF->raster qualité max pour AirPrint
# poppler-utils + python3-pil : utilisés par notre filtre pdftoescpos
RUN apt-get update && apt-get install -y --no-install-recommends \
        cups cups-filters ghostscript \
        avahi-daemon dbus \
        poppler-utils python3 python3-pil \
        usbutils \
    && rm -rf /var/lib/apt/lists/*

# Utilisateur d'administration de l'interface CUPS (https://nas:631)
# Mot de passe redéfini au démarrage via CUPS_ADMIN_PASSWORD (défaut : print)
RUN useradd -m -G lpadmin admin && echo "admin:print" | chpasswd

# Filtre custom ESC/POS + PPD Epson
COPY pdftoescpos /usr/lib/cups/filter/pdftoescpos
COPY tmt88.ppd   /opt/tmt88.ppd
RUN chmod 755 /usr/lib/cups/filter/pdftoescpos

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 631
ENTRYPOINT ["/entrypoint.sh"]
