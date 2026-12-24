#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
    bubblewrap ca-certificates curl diffutils imagemagick nginx-light \
    php-cli php-fpm php-curl php-gd php-intl php-mbstring php-sqlite3 php-xml
# The grain starts its own services with private configuration and sockets.
systemctl disable --now nginx php8.4-fpm
install -d -m 2775 -g sandstorm /opt/mediawiki-build
