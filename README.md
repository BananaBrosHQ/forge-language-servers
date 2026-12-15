# Forge language server packs

This repository is the distribution source for Forge's on-demand language
server installs. Forge's Rust language host remains a coordinator; each pack
contains the upstream language server and any files needed to launch it.

## Supported server catalog

`catalog.json` mirrors the 23 packs and language IDs currently routed by Forge.
It records the upstream project, command/arguments, and runtime requirements.
Twenty-one catalog entries are marked ready for downloadable packs. Dart and
Swift remain external-toolchain entries because their language servers ship
inside their SDKs. Installing a server does not install a project's compiler,
SDK, or build tools unless the pack explicitly includes them. Runtime
requirements are shown in the Forge install prompt.

## Release asset contract

Each release will publish a `manifest.json` and one archive per available pack
and target. Target names use `windows|linux|macos` plus `x64|arm64`. Assets are
versioned with the release tag and named `forge-lsp-<pack>-<target>.<format>`.
The manifest contains the archive URL, SHA-256 digest, unpacked command path,
server version, runtime notes, and any pack dependencies. Forge downloads only
the selected pack, verifies its digest, and installs it in Forge's own data
directory, separate from VS Code.

Pack archives contain files beneath a pack root. They must not contain absolute
paths, parent-directory entries, user data, or another product's mutable cache.
Every published pack must have a tested start command on its declared target.
Where an upstream server depends on Node, Java, Python, Ruby, .NET, or a language
SDK, its release metadata must say whether that runtime is bundled or required
from the machine.

## Current publication state

The latest published release is `v0.1.0`, which contains the initial Rust
Analyzer and Markdown packs. The updated workflow builds all 21 ready packs on
six native runners (Windows, Linux, and macOS on x64 and ARM64) and runs an LSP
initialize/completion smoke for each pack. Pushes and pull requests run the
matrix as validation; only a manual workflow dispatch publishes a release after
all six targets pass.

## Development

Run the catalog, packaging, manifest, and workflow checks with Python 3:

```sh
python3 -m unittest discover -s tests -v
```

Do not commit downloaded server binaries to Git. Publish versioned archives as
GitHub Release assets, with `manifest.json` attached to the same release.
