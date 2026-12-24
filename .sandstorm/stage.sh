#!/bin/bash
set -euo pipefail
app=$1
mkdir -p "$app/.sandstorm"
cp -r .sandstorm/{launcher.sh,version.txt,service-config} "$app/.sandstorm/"
for tree in migration mediawiki; do
    dir=$app/$tree
    cp LocalSettings.php "$dir/"
    find "$dir/extensions" -mindepth 1 -maxdepth 1 ! -name WikiEditor ! -name CodeEditor ! -name ParserFunctions -exec rm -rf {} +
    rm -rf "$dir"/{docs,tests,mw-config,skins/MinervaNeue}
done
cp -r SandstormAuth-extension "$app/mediawiki/extensions/SandstormAuth"
sed -i '1a define("MW_MIGRATION", true);' "$app/migration/LocalSettings.php"
# Only the English CLI updater runs in this tree.
find "$app/migration" -path '*/i18n/*.json' ! -name en.json -delete
echo 'window.parent.postMessage({ setPath: location.pathname + location.search }, "*");' >> "$app/mediawiki/resources/src/startup/startup.js"
cd "$app/migration"
rm -rf resources/{src,lib,assets} vendor/endroid/qr-code/assets extensions/{CodeEditor,WikiEditor}/modules
