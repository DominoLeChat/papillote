# ============================================================
# Ticket Wi-Fi invité — éditez librement, relu à chaque ticket
# Directives : logo, align, size, bold, inverse, text, qr,
#              line, feed, cut
# Variables  : {ssid} {ssid_qr} {voucher} {password}
#              {password_qr} {validite} {note} {date} {heure}
# Préfixe ?var -> la ligne ne s'imprime que si la variable
#                 est non vide. Lignes '#' = commentaires.
# ============================================================
align center
logo wifi
feed 1

text Réseau : *{ssid}*
feed 1

qr WIFI:T:nopass;S:{ssid_qr};;
text 1. Scannez pour rejoindre le réseau

?voucher text 2. Entrez ce code sur la page d'accueil :
?voucher feed 1
?voucher size big
?voucher bold on
?voucher text {voucher}
?voucher bold off
?voucher size normal

?password text Mot de passe :
?password size double
?password text {password}
?password size normal

feed 1
?validite text Valable : {validite}
text Accès personnel à usage unique,
text réseau isolé et sécurisé.
?note feed 1
?note text {note}
cut
