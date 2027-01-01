#!/bin/bash
# Проверява site-pages.sh на истински Apache с настройка като на сървъра и малък заместник на Django.
# Само за GitHub Actions: сменя настройките на Apache на машината.
set -euo pipefail
cd "$(dirname "$0")"
CONF=/etc/apache2/sites-available/pgknma.space.conf
sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq apache2 ssl-cert > /dev/null
sudo a2enmod -q ssl proxy proxy_http rewrite headers > /dev/null
sudo mkdir -p /var/www/blog/dist/assets
echo '<html><head></head><body><div id="root"></div>static</body></html>' | sudo tee /var/www/blog/dist/index.html > /dev/null
echo 'app' | sudo tee /var/www/blog/dist/assets/app.js > /dev/null
echo 'User-agent: file' | sudo tee /var/www/blog/dist/robots.txt > /dev/null
sudo tee "$CONF" > /dev/null <<'APACHE'
<VirtualHost *:443>
    ServerName pgknma.space
    SSLEngine on
    SSLCertificateFile /etc/ssl/certs/ssl-cert-snakeoil.pem
    SSLCertificateKeyFile /etc/ssl/private/ssl-cert-snakeoil.key
    ProxyAddHeaders Off
    ProxyPreserveHost On
    RequestHeader set X-Forwarded-Proto "https"
    ProxyPass /api/ http://127.0.0.1:8000/api/
    ProxyPass /admin/ http://127.0.0.1:8000/admin/
    ProxyPassMatch "^/post/([0-9]+)/?$" "http://127.0.0.1:8000/post/$1"
    DocumentRoot "/var/www/blog/dist"
    <Directory "/var/www/blog/dist">
        Options -Indexes +SymLinksIfOwnerMatch
        AllowOverride None
        Require all granted
        RewriteEngine On
	RewriteCond %{REQUEST_URI} !^/(admin|api|valentines)
	RewriteCond %{REQUEST_FILENAME} !-f
	RewriteCond %{REQUEST_FILENAME} !-d
	RewriteRule ^ /index.html [L]
    </Directory>
</VirtualHost>
APACHE
sudo a2ensite -q pgknma.space > /dev/null; sudo a2dissite -q 000-default > /dev/null
# На част от машините GitHub държи 127.0.0.2:443 за своя програма и Apache не може да вземе порта на всички адреси.
sudo sed -i 's/Listen 443$/Listen 127.0.0.1:443/' /etc/apache2/ports.conf
sudo apachectl configtest
# Веднага след инсталирането услугата понякога още се стартира сама и първият опит пада.
for try in 1 2 3; do
  sudo systemctl restart apache2 && break
  [ "$try" = 3 ] && { sudo journalctl -u apache2 --no-pager | tail -20; exit 1; }
  sudo systemctl reset-failed apache2; sleep 3
done

cat > /tmp/django.py <<'PY'
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        body = '{"maintenance_mode": false}' if self.path == '/api/site-status/' else 'User-agent: django' if self.path == '/robots.txt' else (
            f'<div id="root"></div><script type="module" src="/assets/app.js"></script><meta property="og:url" content="https://pgknma.space{unquote(self.path)}">{self.headers["Host"]} {self.headers["X-Forwarded-Proto"]}')
        self.send_response(404 if 'nyama' in self.path else 200); self.end_headers(); self.wfile.write(body.encode())
    def log_message(self, *_): pass
ThreadingHTTPServer(('127.0.0.1', 8000), Site).serve_forever()
PY
python3 /tmp/django.py & DJANGO=$!
sleep 1
code() { page "$1" -o /dev/null -w '%{http_code}'; }
page() { curl -sk -m 10 --resolve pgknma.space:443:127.0.0.1 "https://pgknma.space$1" "${@:2}"; }
expect() { echo "$1: $2"; page "$2" | grep -qF -- "$3" || { echo "ГРЕШКА: $2 трябваше да има „$3“, а има:"; page "$2" -i | head -20; exit 1; }; }

cp "$CONF" /tmp/before.conf
expect преди /news static
expect преди /robots.txt 'User-agent: file'
sudo bash site-pages.sh
expect страница / 'content="https://pgknma.space/"'
expect страница /news 'https://pgknma.space/news"'
expect домейн /priem-2027 'pgknma.space https'
expect параметри '/news?q=a%20b' 'https://pgknma.space/news?q=a b"'
expect кирилица '/users/%D0%B8%D0%B2%D0%B0%D0%BD%20%D0%BF%D0%B5%D1%82%D1%80%D0%BE%D0%B2' '/users/иван петров"'
expect публикация /post/94 '/post/94"'
expect файл /assets/app.js app
page /assets/app.js -I | grep -qi '^cache-control: public, max-age=31536000, immutable' || { echo "ГРЕШКА: assets/ не се пазят година"; exit 1; }
page /news -I | grep -qi '^cache-control: public, max-age=31536000' && { echo "ГРЕШКА: страниците не бива да се пазят"; exit 1; }
expect правила /robots.txt 'User-agent: django'
expect файл /index.html static
expect сървър /admin/login/ '/admin/login/"'
expect старо /hqs/x static
[ "$(code /nyama-takava)" = 404 ]; [ "$(code /assets/nyama.js)" = 404 ]
sudo bash site-pages.sh | grep -q 'Вече е така'
kill "$DJANGO"; wait "$DJANGO" 2>/dev/null || true
expect "без Django" /news static
[ "$(code /news)" = 503 ]
# Когато страниците не излизат, старата настройка се връща сама; и „--off“ я връща до знак.
sudo cp /tmp/before.conf "$CONF"; sudo systemctl reload apache2
if sudo bash site-pages.sh; then echo "ГРЕШКА: трябваше да се откаже"; exit 1; fi
cmp "$CONF" /tmp/before.conf
python3 /tmp/django.py & sleep 1
sudo bash site-pages.sh; sudo bash site-pages.sh --off
cmp "$CONF" /tmp/before.conf
expect обратно /news static
echo "ГОТОВО"
