# Building MediaWiki with spktool

Install [spktool](https://github.com/mnutt/spktool) and Lima. The project
uses a Debian 13 x86-64 guest. From the checkout, run

```sh
spktool upgradevm
spktool vm create
spktool build
spktool pack --dev build/lima.spk
spktool verify build/lima.spk
```

Use `spktool vm up` to restart an existing VM and `spktool vm provision`
after changing guest dependencies. Use `spktool vm halt` when finished.
The test app ID is stored locally in `.sandstorm/sandstorm-test-app-id`.
For a release, omit `--dev` and use the original app's signing key.

Run `spktool build` before packing. It verifies the upstream archives,
stages the wiki in the guest, copies upstream `HISTORY` for the manifest
and runs both SQLite updaters against an isolated starter database.
Existing 1.37 grains upgrade through 1.43.15 on first launch. Back up
important grains before upgrading. Restore a backup to roll back.

## Runtime files

The checked-in file list covers the guest runtime. To refresh it after
library updates, run the following in `spktool vm ssh` and review the diff.

```sh
cd /opt/app
python3 .sandstorm/refresh-files.py > build/runtime.list
diff -u .sandstorm/sandstorm-files.list build/runtime.list
```

Merge the relevant paths into `.sandstorm/sandstorm-files.list`. Preserve
additional files discovered by `spktool dev`. The package definition also
includes the staged application, migration scripts, starter database and
timezone data so infrequently used files are available without tracing
every language, timezone and upgrade path.

## Check the upgrade

Install Bubblewrap, spk, and the Python requests and Pillow modules for the integration test. The following
commands use empty destination directories for unpacking.

```sh
curl -fLSs https://app-index.sandstorm.io/packages/16bcca05d59606b908681c07b202752a -o build/published.spk
echo "16bcca05d59606b908681c07b202752a51e29ecbbcafcd2b43aa2c7de5e4cc15  build/published.spk" | sha256sum -c -
spk unpack build/published.spk build/before
spk unpack build/lima.spk build/after
python3 scripts/test-upgrade.py build/before build/after
stat -c '%s %n' build/published.spk build/lima.spk
```

The test runs each unpacked launcher in Bubblewrap with a temporary
writable grain and a loopback nginx listener. It creates two revisions,
upgrades, edits again and restarts. It checks history, identity, REST,
group changes, failed revocation and retry, SQLite integrity, fresh creation,
PNG and animated GIF thumbnails. It also simulates a patch version bump
and checks that the launcher rejects a downgrade. Timings
measure process launch through the first HTML response with the OS file
cache left intact. For an end-to-end Sandstorm check, install a rekeyed
baseline and the new package under the same disposable app ID.
