# Language Server Pack Research

Reviewed 2026-12-15 against the 23 entries in `catalog.json`. The goal is a downloadable server pack that works independently of a VS Code installation on Windows, Linux, and macOS, with x64 and ARM64 targets where the upstream supports them.

## What a pack means

A server pack should contain the language server, its launch files and data, and the license/third-party notices needed to redistribute it. Each downloadable pack must work outside a VS Code installation. Each Node.js pack includes its own Node runtime; Java and XML each include a trimmed Java 25 runtime.

A language server's runtime and a project's compiler/SDK are separate requirements. Bundling the server runtime makes the LSP start; some servers still need the project's language SDK, compiler, build system, database, or shell for complete workspace intelligence. Forge should show those as distinct requirements. Dart and Swift are external-toolchain entries because their LSPs ship as part of their language toolchains.

## Per-pack inventory

| Forge pack | Proposed server and uploaded payload | Additional requirements / platform notes | Finding |
|---|---|---|---|
| TypeScript / JavaScript | [typescript-language-server](https://github.com/typescript-language-server/typescript-language-server) 6.1.0, production npm dependencies, TypeScript 5.9.3, and bundled Node.js 22.24.0. | The pack carries Node for server startup. Workspace SDKs and dependencies remain separate. | Ready for all six targets. |
| JSON | [VS Code JSON Language Server](https://github.com/microsoft/vscode/tree/main/extensions/json-language-features/server) from `vscode-langservers-extracted` 4.10.0, production dependencies, and bundled Node.js 22.24.0. | JSON schema associations may fetch schemas from their URLs; include common schemas or document network use. | Ready for all six targets. |
| HTML | [VS Code HTML Language Server](https://github.com/microsoft/vscode/tree/main/extensions/html-language-features/server) from `vscode-langservers-extracted` 4.10.0, production dependencies, and bundled Node.js 22.24.0. | Packaged outside the VS Code extension host with dependency notices. | Ready for all six targets. |
| CSS / SCSS / LESS | [VS Code CSS Language Server](https://github.com/microsoft/vscode/tree/main/extensions/css-language-features/server) from `vscode-langservers-extracted` 4.10.0, production dependencies, and bundled Node.js 22.24.0. | Include the CSS language-service licenses and the required attribution for its Mozilla-derived data (CC BY-SA 2.5). | Ready for all six targets. |
| XML | [Eclipse LemMinX](https://github.com/eclipse-lemminx/lemminx) 0.31.2 uber JAR and its embedded third-party notices, with a bundled Java 25 runtime. | The Java runtime is included in the pack. XML catalogs and schemas can add validation detail. | Ready for all six targets; Linux x64 initialize/completion smoke passes. |
| Rust | [rust-analyzer](https://github.com/rust-lang/rust-analyzer) executable plus MIT/Apache license files. | Upstream publishes Windows, Linux, and macOS x64/ARM64 executables. Rust/Cargo remains a separate project toolchain for full Cargo workspace analysis. | Direct upstream artifacts for all six desktop targets. |
| Dart | Use the user's installed [Dart SDK](https://dart.dev/get-dart), launched as `dart language-server --protocol=lsp`; Forge detects the SDK and does not download it as a server pack. | The server is part of the full SDK. Flutter projects may use Flutter's bundled Dart SDK. | External toolchain; the Dart SDK must be installed. |
| Java | [Eclipse JDT Language Server](https://github.com/eclipse-jdtls/eclipse.jdt.ls) 1.64.0 distribution, plugins and extracted EPL/third-party notices, with bundled Java 25 runtime. | A project JDK, Maven or Gradle setup improves workspace analysis. | Ready for all six targets; Linux x64 initialize/completion smoke passes. |
| Python | [Pyright](https://github.com/microsoft/pyright) 1.1.414, production dependencies, and bundled Node.js 22.24.0. | A Python interpreter is not required to start Pyright, but a workspace interpreter/environment improves environment-aware diagnostics and import resolution. | Ready for all six targets. |
| Go | [gopls](https://github.com/golang/tools/tree/master/gopls) native executable built from a pinned upstream version, plus license files. | Upstream installs via `go install` and runs `go` to inspect workspaces. Build the server for each target; Go SDK is separate and needed for strong project analysis. | Build from source; Go is not needed just to launch the compiled server. |
| C / C++ | `clangd-bin` 23.1.7 target-specific wheels, extracted executable, builtin resource headers, and LLVM notices. Each wheel is pinned by SHA-256 in the builder. | Accurate workspace results need a compilation database and often a project compiler. | Ready for all six targets. |
| C# | [csharp-ls](https://github.com/razzmatazz/csharp-language-server) 0.28.0 built as a self-contained per-platform .NET executable, with MIT and runtime dependency notices. | The .NET 10 SDK is required for server initialization and project loading; it is not bundled. | Ready for all six targets; Linux x64 initialize/completion smoke passes with the SDK and a project fixture. |
| PHP | [php-lsp](https://github.com/jorgsowa/php-lsp) v0.34.0, a Rust MIT-licensed server; use upstream binaries where available and build Windows ARM64 from the pinned Git tag in native CI. | PHP is recommended for project-aware analysis. The Forge command is exposed as `intelephense` for catalog compatibility. | Ready for all six targets. |
| Ruby | [Ruby LSP](https://github.com/Shopify/ruby-lsp) 0.26.11, pinned runtime gems, pre-resolved standalone bundle, and per-gem notices. Native gem extensions are built on the matching target. | Ruby 3.4.x must be installed; the pack does not contain the Ruby interpreter. Project Ruby versions and installed gems affect framework-aware completion. | Ready for all six targets; Linux x64 initialize and local-variable completion smoke passes. Native builds run on each target's CI runner. |
| Kotlin | [kotlin-analyzer](https://github.com/bash-spbu/kotlin-analyzer) v1.3.0, a native Rust language server, with upstream notices. Forge builds Windows ARM64 from the pinned Git tag in native CI. | Gradle, Maven, a JDK, or the Android SDK may be needed for full project analysis. | Ready for all six targets. |
| Swift | [SourceKit-LSP](https://github.com/swiftlang/sourcekit-lsp) ships inside the official Swift toolchain, so the reliable pack is the toolchain with its compiler, SourceKit, libraries, and notices. | Swift.org lists SourceKit-LSP on macOS, Linux, and Windows. HEAD checks of Swift 6.4.3 official downloads measured 1.13 GB Linux x64, 1.59 GB macOS, and 2.10 GB Windows x64 before Forge repackaging. Windows also requires Visual Studio C++ tools, Windows SDK, Python, and Git; Forge cannot claim a fresh Windows machine is ready without those. Measure ARM64 downloads before publication. | Technically packable for all three OS families, but exceptionally large and Windows has external prerequisites. |
| SQL | [sql-language-server](https://github.com/joe-re/sql-language-server) 1.7.1, production npm dependencies, notices, and bundled Node.js 22.24.0. | A database connection improves schema-aware completions; do not upload credentials or user config. | Ready for all six targets. |
| YAML | [yaml-language-server](https://github.com/redhat-developer/yaml-language-server) 2.0.0, production npm dependencies, and bundled Node.js 22.24.0. | Include schemas or document that schema-store data is fetched as needed. | Ready for all six targets. |
| Shell / Bash | [bash-language-server](https://github.com/bash-lsp/bash-language-server) 5.8.1, production npm dependencies, and bundled Node.js 22.24.0. | ShellCheck, shfmt, and a Bash runtime remain external optional tools. Windows users need Git Bash/WSL for shell-aware project behavior. | Ready for all six targets. |
| Markdown | [Markdown Oxide](https://github.com/Feel-ix-343/markdown-oxide) v0.25.12 native executable and Apache-2.0 license. Forge builds Windows ARM64 from the pinned Git tag in native CI. | Native executable; project Markdown remains in the workspace. | Ready for all six targets. |
| Dockerfile | Docker's native [Docker Language Server](https://github.com/docker/docker-language-server) v0.20.2, a Go executable under Apache-2.0. | Supports Dockerfiles plus Compose and Bake. Some Dockerfile features depend on Docker Buildx. Launch with `docker-langserver start --stdio`. | Ready for all six targets. |
| CMake | [neocmakelsp](https://github.com/neocmakelsp/neocmakelsp) v0.12.0, a Rust MIT server, packaged with its native executable. | Upstream provides Windows x64/ARM64, Linux x64/ARM64, and a universal macOS binary. External formatters/linters are optional. | Ready for all six targets. |
| Makefile | [owenrumney/make-ls](https://github.com/owenrumney/make-ls) v0.1.27, a Go/MIT server with native release executables. | GNU Make is needed to build projects; the server binary itself is included. | Ready for all six targets. |

## Shared runtimes and project SDKs

Runtime files are included in each applicable pack archive so Forge can install one language server without coordinating a separate runtime pack:

- **Node.js 22.24.0:** bundled separately in TypeScript, JSON, HTML, CSS, Pyright, YAML, Bash, and SQL packs.
- **Java 25:** bundled separately in JDTLS and LemMinX packs.
- **Ruby:** system Ruby 3.4.x is required to run the packaged Ruby LSP gems; native gems are built for the target ABI.
- **.NET SDK:** required for C# project workspaces; the LSP can be self-contained separately.
- **Dart and Swift:** the language server is part of the SDK/toolchain itself.
- **Go / Rust / C++ / PHP:** build the server executables for Forge. Their project toolchains or build databases are separate requirements for workspace-level analysis.
- **ShellCheck, shfmt, Docker Buildx, CMake formatters, and database connections:** optional tools/configuration, not bundled into the core server pack unless the pack explicitly declares them.

The release manifest records a SHA-256 digest for every target archive. Forge installs the selected server under its own data directory and must never locate a server under VS Code's extension/cache directories.

## Recommended follow-through

1. Run the catalog and packaging unit tests, then build on native Windows, Linux, and macOS x64/ARM64 runners.
2. Smoke-test LSP initialize and completion for every ready pack on every target; add diagnostics fixtures and missing-runtime behavior as the smoke harness expands.
3. Merge the six build indexes, validate each archive and its required license files, then publish target archives with a checksummed manifest.
4. Keep Dart and Swift as external-toolchain entries so Forge can discover installed SDKs without downloading full SDK archives.

## Evidence links

- Swift SourceKit-LSP/toolchain and platform support: [SourceKit-LSP README](https://github.com/swiftlang/sourcekit-lsp), [Swift platform support](https://www.swift.org/platform-support/), [Windows Swift prerequisites](https://www.swift.org/install/windows/manual/).
- Dart LSP and SDK distribution: [Dart LSP command](https://github.com/dart-lang/sdk/blob/main/pkg/analysis_server/tool/lsp_spec/README.md), [Dart SDK downloads](https://dart.dev/get-dart).
- Kotlin language server and native target builds: [kotlin-analyzer](https://github.com/bash-spbu/kotlin-analyzer).
- Java runtime requirement: [Eclipse JDT LS](https://github.com/eclipse-jdtls/eclipse.jdt.ls).
- C/C++ binaries and platform availability: [clangd release packaging](https://github.com/clangd/clangd/blob/master/releases.md), [LLVM binary releases](https://github.com/llvm/llvm-project/releases).
- PHP pack source: [Rust php-lsp](https://github.com/jorgsowa/php-lsp).
- CMake replacement/features/assets: [neocmakelsp repository](https://github.com/neocmakelsp/neocmakelsp), [v0.12.0 release](https://github.com/neocmakelsp/neocmakelsp/releases/tag/v0.12.0).
- Docker and Makefile server contracts: [Docker Language Server](https://github.com/docker/docker-language-server), [make-ls candidate](https://github.com/owenrumney/make-ls).
