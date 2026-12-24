@0xb2b626bd4d31c1ba;

using Spk = import "/sandstorm/package.capnp";
# This imports:
#   $SANDSTORM_HOME/latest/usr/include/sandstorm/package.capnp
# Check out that file to see the full, documented package definition format.

const pkgdef :Spk.PackageDefinition = (
  # The package definition. Note that the spk tool looks specifically for the
  # "pkgdef" constant.

  id = "p04q48xd2kgkystkrda5n77kdns6u569wnactgh904tf7s3vev70",
  # Your app ID is actually its public key. The private key was placed in
  # your keyring. All updates must be signed with the same key.

  manifest = (
    # This manifest is included in your app package to tell Sandstorm
    # about your app.

    appTitle = (defaultText = "MediaWiki"),

    appVersion = 7,  # Increment this for every release.

    appMarketingVersion = (defaultText = embed "version.txt"),

    actions = [
      # Define your "new document" handlers ere.
      ( title = (defaultText = "New MediaWiki"),
        nounPhrase = (defaultText = "wiki"),
        command = .myCommand
        # The command to run when starting for the first time. (".myCommand"
        # is just a constant defined at the bottom of the file.)
      )
    ],

    continueCommand = .myCommand,

    metadata = (
      icons = (
        appGrid = .mediawikiLogo,
        grain = .mediawikiLogo,
        market = .mediawikiLogo,
      ),

      website = "https://www.mediawiki.org",
      codeUrl = "https://github.com/sandstorm-org/mediawiki-sandstorm",
      license = (openSource = gpl2),
      categories = [productivity],

      author = (
        contactEmail = "ian@zenhack.net",
        pgpSignature = embed "pgp-signature",
        upstreamAuthor = "MediaWiki Contributors",
      ),
      pgpKeyring = embed "pgp-keyring",

      description = (defaultText = embed "description.md"),
      shortDescription = (defaultText = "Wiki"),

      changeLog = (defaultText = embed "../build/HISTORY"),

      screenshots = [
        (width = 448, height = 351, png = embed "sandstorm-screenshot.png")
      ],
    ),
  ),

  sourceMap = (searchPath = [
    (packagePath = "opt/app", sourcePath = "/opt/mediawiki-build/app"),
    (sourcePath = "/", hidePaths = [
      "home", "proc", "sys", "opt/app", "host-dot-sandstorm",
      "etc/passwd", "etc/hosts", "etc/host.conf", "etc/nsswitch.conf", "etc/resolv.conf",
    ]),
  ]),

  fileList = "/opt/app/.sandstorm/sandstorm-files.list",
  # These trees contain only the selected release files, migration CLI and starter DB.
  # A dev session cannot exercise every language, skin, or database upgrade.
  alwaysInclude = [
    "opt/app/mediawiki", "opt/app/migration", "opt/app/init-var/wiki",
    "usr/share/zoneinfo",
  ],

  bridgeConfig = (
    viewInfo = (
      permissions = [
          # N.B. the way the auth plugin works, the permission names
          # should each match a group defined in $wgGroupPermissions
          # in LocalSettings.php.
          (name = "sysop"),
        ],
      roles = [(title = (defaultText = "admin"),
                permissions = [true],
                verbPhrase = (defaultText = "can administer wiki")),
               (title = (defaultText = "editor"),
                permissions = [false],
                verbPhrase = (defaultText = "can view or edit any article"),
                default = true)],
    )
  ),
);

const mediawikiLogo :Spk.Metadata.Icon = (svg = ( embed "app-graphics/mediawiki.svg"));

const myCommand :Spk.Manifest.Command = (
  # Here we define the command used to start up your server.
  argv = ["/sandstorm-http-bridge", "8000", "--", "/opt/app/.sandstorm/launcher.sh"],
  environ = [
    # Note that this defines the *entire* environment seen by your app.
    (key = "PATH", value = "/usr/local/bin:/usr/bin:/bin"),
    (key = "HOME", value = "/var")
  ]
);
