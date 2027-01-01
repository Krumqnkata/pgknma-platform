#!/bin/bash
# Прекарва страниците на сайта през Django, за да има всяка свое заглавие, описание и картинка в Google и
# при споделяне във Facebook (backend/blog/site_shell.py). Файловете (снимки, скриптове) пак ги дава Apache,
# а тези в assets/ браузърът пази цяла година: новата версия идва с ново име на файла.
#
#   sudo bash site-pages.sh        включва
#   sudo bash site-pages.sh --off  връща както беше
#
# Пуска се наново, когато този файл се смени. Прави копие, проверява настройката, зарежда я и отваря няколко страници. При грешка сам връща старото.
set -euo pipefail
[ "$EUID" = 0 ] || { echo "Пуснете го със sudo."; exit 1; }

CONF=/etc/apache2/sites-available/pgknma.space.conf
FOLDER='<Directory "/var/www/blog/dist">'
HOST=pgknma.space
BEGIN='# BEGIN страници през Django (deploy/site-pages.sh)'
END='# END страници през Django'

[ -f "$CONF" ] || { echo "Няма $CONF."; exit 1; }
NEW=$(mktemp) BACKUP=/root/pgknma.space.conf.$(date +%Y%m%d-%H%M%S)
trap 'rm -f "$NEW"' EXIT

# Първо без предишния блок, за да може да се пуска повече от веднъж.
awk -v begin="$BEGIN" -v end="$END" 'index($0, begin) { skip = 1 } !skip { print } index($0, end) { skip = 0 }' "$CONF" > "$NEW"
if [ "${1:-}" != --off ]; then
  BLOCK=$(cat <<'APACHE'
        # Без това Apache отговаря на „/“ със самия index.html, въпреки правилото по-долу.
        DirectoryCheckHandler On
        RewriteRule ^$ http://127.0.0.1:8000/ [P,L]
        # Сменя се от админ панела. Файлът в dist е за времето, в което Django не работи.
        RewriteRule ^robots\.txt$ http://127.0.0.1:8000/robots.txt [P,L]
        RewriteCond %{REQUEST_FILENAME} !-f
        RewriteCond %{REQUEST_FILENAME} !-d
        RewriteRule ^(?!(?:admin|api|valentines|hqs)(?:/|$))(.+)$ http://127.0.0.1:8000/$1 [P,L]
        # Ако Django не работи, сайтът се отваря както преди, само без собственото заглавие.
        ErrorDocument 502 /index.html
        ErrorDocument 503 /index.html
        ErrorDocument 504 /index.html
        # Всеки файл в assets/ носи версията в името си, затова браузърът може да го пази година.
        <If "%{REQUEST_URI} =~ m#^/assets/#">
            Header set Cache-Control "public, max-age=31536000, immutable"
        </If>
APACHE
)
  BLOCK="        $BEGIN"$'\n'"$BLOCK"$'\n'"        $END"
  WITH=$(mktemp)
  BLOCK="$BLOCK" awk -v folder="$FOLDER" '
    { print }
    index($0, folder) { inside = 1 }
    inside && /RewriteEngine[ \t]+On/ { print ENVIRON["BLOCK"]; inside = 0; done = 1 }
    /<\/Directory>/ { inside = 0 }
    END { exit !done }' "$NEW" > "$WITH" || { rm -f "$WITH"; echo "Не намерих RewriteEngine On в $FOLDER. Нищо не е променено."; exit 1; }
  mv "$WITH" "$NEW"
fi
if cmp -s "$NEW" "$CONF"; then echo "Вече е така. Нищо не е променено."; exit 0; fi

cp -p "$CONF" "$BACKUP"
undo() {
  cat "$BACKUP" > "$CONF"
  apachectl configtest > /dev/null 2>&1 && systemctl reload apache2
  echo "ГРЕШКА: $1 Върнах старата настройка."
  exit 1
}
cat "$NEW" > "$CONF"
apachectl configtest || undo "Apache не приема настройката."
systemctl reload apache2 || undo "Apache не се презареди."
sleep 1

page() { curl -sk -m 20 --resolve "$HOST:443:127.0.0.1" "https://$HOST$1"; }
works() {
  page / | grep -q 'id="root"' || return 1
  page /api/site-status/ | grep -q maintenance_mode || return 1
  page /index.html | grep -q 'id="root"' || return 1
  [ "${1:-}" = --off ] || page / | grep -q 'property="og:url"' || return 1
  [ "${1:-}" = --off ] || page /robots.txt | grep -qi '^user-agent' || return 1
  [ "${1:-}" = --off ] || page /news | grep -q 'property="og:url" content="[^"]*/news"' || return 1
  [ "${1:-}" = --off ] || kept_a_year "$(page / | grep -o '/assets/[^"]*\.js' | head -n 1)" || return 1
}
# Страница без файл от assets/ няма какво да покаже тук.
kept_a_year() { [ -z "$1" ] || curl -skI -m 20 --resolve "$HOST:443:127.0.0.1" "https://$HOST$1" | grep -qi '^cache-control: public, max-age=31536000, immutable'; }
works "${1:-}" || { sleep 5; works "${1:-}"; } || undo "Страниците не излязоха както трябва."
if [ "${1:-}" = --off ]; then echo "ГОТОВО. Върнато е както беше."; else echo "ГОТОВО. Всяка страница вече има свое заглавие, а файловете в assets/ се пазят година."; fi
echo "Копие на старата настройка: $BACKUP"
