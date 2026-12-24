#!/bin/bash

set -euo pipefail

wait_for() {
    local service=$1
    local file=$2
    while [ ! -e "$file" ] ; do
        echo "waiting for $service to be available at $file."
        sleep .1
    done
}

if [ ! -e /var/wgSecretKey.php ]; then
	key="$(dd if=/dev/urandom bs=1 count=32 | base64)"
	echo '<?php $wgSecretKey = "'"$key"'";' > /var/wgSecretKey.php
fi

CURRENT_VERSION="$(cat /opt/app/.sandstorm/version.txt)"
if [ ! -e /var/VERSION ]; then
	cp -r /opt/app/init-var/* /var/
	mkdir -p /var/lib/nginx
fi

[[ "$(cat /var/VERSION)" == "${CURRENT_VERSION}" ]] || (cd /opt/app/mediawiki && php maintenance/update.php --quick && echo $CURRENT_VERSION > /var/VERSION)

# Wipe /var/run, since pidfiles and socket files from previous launches should go away
# TODO someday: I'd prefer a tmpfs for these.
rm -rf /var/run
mkdir -p /var/run/php

# Rotate log files larger than 512K
log_files="$(find /var/log -type f -name '*.log')"
for f in $log_files; do
    if [ $(du -b "$f" | awk '{print $1}') -ge $((512 * 1024)) ] ; then
        mv $f $f.1
    fi
done

# Make /var/mediawiki-cache since we configured MW to store some cache
# files here.
mkdir -p /var/mediawiki-cache

# If we haven't created /var/mediawiki-images to store user uploads yet,
# do that now.
test -e /var/mediawiki-images || cp -r /opt/app/mediawiki/images.orig /var/mediawiki-images

# Spawn php
/usr/sbin/php-fpm8.2 --nodaemonize --fpm-config /etc/php/8.2/fpm/php-fpm.conf &
# Wait until php has bound its socket, indicating readiness
wait_for php-fpm8.2 /var/run/php/php8.2-fpm.sock

# Start nginx.
/usr/sbin/nginx \
	-c /opt/app/.sandstorm/service-config/nginx.conf \
	-g "daemon off;"
