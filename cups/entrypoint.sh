#!/bin/bash
# ============================================================================
# Démarre Avahi (AirPrint) + CUPS, puis crée les files 'zebra' et 'epson'.
# Idempotent : relançable sans casser la configuration persistée.
# ============================================================================
set -e

EPSON_BAUD="${EPSON_BAUD:-19200}"

# --- Mot de passe de l'interface d'administration CUPS ----------------------
echo "admin:${CUPS_ADMIN_PASSWORD:-print}" | chpasswd

# --- Avahi : publication Bonjour/mDNS des files partagées (AirPrint) --------
mkdir -p /var/run/dbus
dbus-daemon --system 2>/dev/null || true
avahi-daemon -D 2>/dev/null || true

# --- Démarrage temporaire de CUPS pour la configuration ---------------------
cupsd
sleep 3
cupsctl --remote-admin --remote-any --share-printers WebInterface=yes

# --- File ZEBRA : détection auto de l'URI USB (0a5f:0009) -------------------
ZEBRA_URI=$(lpinfo -v 2>/dev/null | awk '/usb:.*(LP2844|Zebra)/{print $2; exit}')
if [ -n "$ZEBRA_URI" ]; then
    lpadmin -p zebra -E -v "$ZEBRA_URI" \
        -m drv:///sample.drv/zebraep2.ppd \
        -o PageSize=w288h432 \
        -o Resolution=203dpi \
        -o Darkness=20 \
        -o printer-is-shared=true \
        -o printer-error-policy=retry-job
    echo "✅ File 'zebra' -> $ZEBRA_URI (EPL2, 4x6\", 203dpi)"
else
    echo "⚠️  Zebra LP2844 non détectée (branchée et allumée ?)"
fi

# --- File EPSON : port série CH340, flux DTR/DSR (défaut TM-T88II) ----------
if [ -e /dev/ttyUSB0 ]; then
    lpadmin -p epson -E \
        -v "serial:/dev/ttyUSB0?baud=${EPSON_BAUD}+bits=8+parity=none+flow=dtrdsr" \
        -P /opt/tmt88.ppd \
        -o printer-is-shared=true \
        -o printer-error-policy=retry-job
    echo "✅ File 'epson' -> /dev/ttyUSB0 @ ${EPSON_BAUD} bauds"
else
    echo "⚠️  /dev/ttyUSB0 absent (adaptateur CH340 non passé au conteneur ?)"
fi

# --- Relance de CUPS au premier plan (PID 1, logs vers Docker) ---------------
kill "$(cat /var/run/cups/cupsd.pid 2>/dev/null)" 2>/dev/null || true
sleep 1
exec cupsd -f
