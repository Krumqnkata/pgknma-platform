#!/bin/bash
# Подготвя сървъра за автоматичното качване. Пуска се веднъж, със sudo, и пак при промяна на pgknma-deploy:
#   sudo bash install.sh <файл с публичния ключ на GitHub Actions>
set -euo pipefail
[ "$EUID" = 0 ] || { echo "Пуснете го със sudo."; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd) USER_NAME=pgknma-deploy HOME_DIR=/var/lib/pgknma-deploy-ssh SCRIPT=/usr/local/sbin/pgknma-deploy
KEY=$(cat "${1:?Липсва файлът с публичния ключ}")
[[ $KEY =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+(\ [A-Za-z0-9._@-]+)?$ ]] || { echo "Това не е публичен ключ."; exit 1; }

bash -n "$HERE/pgknma-deploy"
install -o root -g root -m 755 "$HERE/pgknma-deploy" "$SCRIPT"

# Потребител без парола. Ключът му може само да подаде нова версия на скрипта, нищо друго.
id "$USER_NAME" > /dev/null 2>&1 || useradd --system --create-home --home-dir "$HOME_DIR" --shell /bin/sh "$USER_NAME"
usermod -p '*' "$USER_NAME"
install -d -o root -g root -m 755 "$HOME_DIR" "$HOME_DIR/.ssh"
echo "restrict,command=\"sudo -n $SCRIPT\" $KEY" > "$HOME_DIR/.ssh/authorized_keys"
chmod 644 "$HOME_DIR/.ssh/authorized_keys"

RULE=$(mktemp)
echo "$USER_NAME ALL=(root) NOPASSWD: $SCRIPT \"\"" > "$RULE"
visudo -cqf "$RULE"
install -o root -g root -m 440 "$RULE" /etc/sudoers.d/pgknma-deploy
rm -f "$RULE"

echo "ГОТОВО. Сървърът приема нови версии от GitHub."
