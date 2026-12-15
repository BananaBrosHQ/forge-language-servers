# Forge language server packs

This repository is the distribution source for Forge's on-demand language
server installs. Forge's Rust language host remains a coordinator; each pack
contains the upstream language server and any files needed to launch it.

## Supported server catalog

`catalog.json` mirrors the 23 packs and language IDs currently routed by Forge.
It records the upstream project, command/arguments, and runtime requirements.
Installing a language server does not install a language SDK or compiler unless
the pack explicitly includes one. Runtime requirements are shown in the Forge
install prompt.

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

The current PHP command points at Intelephense. Its upstream states that the
language server is proprietary, so that pack is blocked from Forge-hosted
mirrors until redistribution terms are confirmed or Forge selects a
redistributable alternative ([upstream license note](https://github.com/bmewburn/vscode-intelephense#licence)).

## Current publication state

The `v0.1.0` release publishes Rust Analyzer on Windows, Linux, and macOS for
x64 and ARM64, plus Marksman on Linux x64/ARM64, both macOS architectures, and
Windows x64. Other catalog entries are not downloadable yet. The release
workflow is manual so each pack set is tested before it becomes the latest
install catalog.

## Development

Run the catalog checks with Python 3:

```sh
python3 -m unittest discover -s tests -v
```

Do not commit downloaded server binaries to Git. Publish versioned archives as
GitHub Release assets, with `manifest.json` attached to the same release.
