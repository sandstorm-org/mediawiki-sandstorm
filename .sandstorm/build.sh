#!/bin/bash
# Run by spktool build and spktool dev in the Lima guest.
set -euo pipefail
cd /opt/app
# virtiofs only maps the checkout owner's primary group.
primary_group=$(id -gn "$(id -un)")
if [[ $(id -gn) != "$primary_group" ]]; then
    exec sudo -n -u "$(id -un)" /opt/app/.sandstorm/build.sh
fi

mkdir -p build
work=/opt/mediawiki-build
exec 9>"$work/build.lock"
flock 9
version=$(<.sandstorm/version.txt)
for v in 1.43.15 "$version"; do
    file=mediawiki-$v.tar.gz
    grep -Fq "  $file" .sandstorm/releases.sha256
    if [[ ! -e build/$file ]]; then
        curl -fLSs --retry 3 "https://releases.wikimedia.org/mediawiki/${v%.*}/$file" -o "build/$file.part"
        mv "build/$file.part" "build/$file"
    fi
done
(cd build && sha256sum -c ../.sandstorm/releases.sha256)

# Extract on the guest filesystem to avoid tens of thousands of virtiofs writes.
stage=$(mktemp -d "$work/stage.XXXXXX")
trap 'rm -rf "$stage"' EXIT
app=$stage/app
mkdir -p "$app"/{mediawiki,migration}
tar xf build/mediawiki-1.43.15.tar.gz --strip-components=1 -C "$app/migration"
tar xf "build/mediawiki-$version.tar.gz" --strip-components=1 -C "$app/mediawiki"
bash .sandstorm/stage.sh "$app"
cp "$app/mediawiki/HISTORY" build/HISTORY

# Run both updaters on a private /var, never the VM's Sandstorm data.
cp -r init-var "$stage/seed"
bwrap --ro-bind / / --ro-bind "$app" /opt/app --bind "$stage/seed" /var \
    --dev /dev --proc /proc --tmpfs /tmp --clearenv \
    --setenv PATH /usr/bin:/bin --setenv HOME /var \
    /opt/app/.sandstorm/launcher.sh --seed
mkdir -p "$app/init-var/wiki"
cp "$stage/seed/wiki/"*.sqlite "$app/init-var/wiki/"
rm -rf "$work/app"
mv "$app" "$work/app"
