#!/bin/bash
set -euo pipefail
cd /opt/app
config=$PWD/.sandstorm/service-config
export PHPRC=$config/php.ini PHP_INI_SCAN_DIR=
mkdir -p /var/{log,run/php,lib/nginx,mediawiki-images,mediawiki-cache}
for log in /var/log/*.log /var/log/nginx/*.log; do
    if [[ -f $log && $(stat -c %s "$log") -ge 524288 ]]; then
        mv "$log" "$log.1"
    fi
done
if [[ ! -s /var/wgSecretKey.php ]]; then
    php -r 'echo "<?php \$wgSecretKey = \"", bin2hex(random_bytes(32)), "\";";' > /var/key.new
    mv /var/key.new /var/wgSecretKey.php
fi

version=$(<.sandstorm/version.txt)
if [[ ! -e /var/VERSION && ! -e /var/wiki ]]; then
    # The build has already run both updaters for empty grains.
    mkdir -p /var/wiki.new
    cp init-var/wiki/*.sqlite /var/wiki.new/
    printf "%s\n" "$version" > /var/wiki.new/seed-version
    mv /var/wiki.new /var/wiki
fi
if [[ ! -e /var/VERSION && -f /var/wiki/seed-version ]]; then
    mv /var/wiki/seed-version /var/VERSION
fi
[[ -s /var/wiki/wiki.sqlite ]] || exit 1
current=$(< /var/VERSION) || current=unknown
upgrade() {
    (cd "$1" && php maintenance/run.php update --quick)
    printf '%s\n' "$2" > /var/VERSION.new
    mv /var/VERSION.new /var/VERSION
}
if [[ $current != "$version" ]]; then
    case "$current" in
        1.37.*) upgrade migration 1.43.15 ;;
        1.43.*) ;;
        "${version%.*}".*)
            # Only accept earlier numeric patches of the target release.
            if [[ ! ${current##*.} =~ ^[0-9]+$ ]] ||
                ! php -r 'exit(version_compare($argv[1], $argv[2], "<") ? 0 : 1);' "$current" "$version"; then
                echo "Cannot upgrade grain from $current to $version" >&2
                exit 1
            fi ;;
        *) echo "Unsupported grain version: $current" >&2; exit 1 ;;
    esac
    upgrade mediawiki "$version"
fi
if [[ ${1:-} == --seed ]]; then exit 0; fi
rm -f /var/run/php/wiki.sock
/usr/sbin/php-fpm8.4 -y "$config/fpm.conf" &
pid=$!
while [[ ! -S /var/run/php/wiki.sock ]]; do
    kill -0 "$pid"
    sleep .01
done
exec /usr/sbin/nginx -e stderr -c "$config/nginx.conf" -g 'daemon off;'
