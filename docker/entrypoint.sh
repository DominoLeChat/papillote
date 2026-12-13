#!/bin/bash
# ============================================================================
# Papillote : démarre dbus + Avahi (AirPrint) + CUPS, puis l'application web.
# Les files d'impression sont créées par l'application depuis ses Réglages.
# ============================================================================
set -e

mkdir -p /data /run/dbus /run/avahi-daemon
rm -f /run/dbus/pid /run/avahi-daemon/pid

if [ "${PAPILLOTE_AIRPRINT:-1}" = "1" ]; then
    dbus-daemon --system 2>/dev/null || true
    avahi-daemon -D --no-drop-root 2>/dev/null || echo "⚠️  Avahi non démarré : pas d'AirPrint (un autre avahi tourne-t-il sur l'hôte ?)"
fi

# Configuration CUPS persistée dans /data/cups
if [ ! -d /data/cups ]; then
    cp -a /etc/cups /data/cups
fi
rm -rf /etc/cups && ln -s /data/cups /etc/cups

cupsd
for i in $(seq 1 20); do lpstat -r >/dev/null 2>&1 && break; sleep 0.5; done
cupsctl --no-remote-admin --remote-any --share-printers WebInterface=yes || true

exec python /app/app.py
