import json
import io
import os
import struct
import tempfile
import tarfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import build_native_packs as pack_builder
from scripts.build_native_packs import (
    ASSET_MAP,
    CLANGD_VERSION,
    CLANGD_WHEEL_ASSETS,
    CLANGD_WHEEL_SHA256,
    GO_MODULES,
    GO_LICENSE_OVERRIDES,
    GO_TARGETS,
    NODE_PACKAGES,
    NODE_RUNTIME_ASSETS,
    DOTNET_PACKS,
    DOTNET_RUNTIME_IDS,
    JAVA_PACKS,
    JAVA_RUNTIME_ASSETS,
    JAVA_RUNTIME_MODULES,
    JAVA_RUNTIME_OPTIONS,
    JDTLS_ASSET,
    LEMMINX_ASSET,
    RUBY_PACKS,
    RUBY_GEM_VERSIONS,
    TARGETS,
    archive_payload,
    binary_architectures,
    collect_npm_licenses,
    collect_dotnet_licenses,
    copy_java_distribution_licenses,
    copy_lemminx_licenses,
    extract_java_distribution,
    extract_jdk_archive,
    extract_csharp_source,
    extract_clangd_wheel,
    build_go_pack,
    build_ruby_pack,
    go_target_environment,
    node_asset_name,
    node_package_overrides,
    node_package_specifications,
    cached_npm_application,
    request_bytes,
    safe_relative_path,
    ruby_gem_versions_command,
    typescript_proxy_source,
    validate_binary_target,
    write_java_launcher,
    write_lemminx_launcher,
    write_node_launcher,
    copy_ruby_gem_licenses,
    write_ruby_launcher,
    write_ruby_bundle_manifest,
    write_server_files,
)
from scripts.create_manifest import build_manifest, validate_archive
from scripts.merge_build_indexes import merge
from scripts.smoke_lsp import (
    stop_server_process,
    windows_executable_cleanup_command,
)


class NativePackTests(unittest.TestCase):
    def test_smoke_process_cleanup_terminates_windows_child_tree(self):
        class FakeProcess:
            pid = 1234
            returncode = None

            def poll(self):
                return self.returncode

            def kill(self):
                self.returncode = -9

            def terminate(self):
                raise AssertionError("Windows cleanup should terminate the process tree")

            def wait(self, timeout):
                self.assert_timeout = timeout
                return self.returncode

        process = FakeProcess()

        def terminate(command, **_kwargs):
            if command[0] == "taskkill":
                self.assertEqual(command, ["taskkill", "/PID", "1234", "/T", "/F"])
                process.returncode = 1
            else:
                self.assertEqual(command[0], "powershell.exe")

        with patch("scripts.smoke_lsp.subprocess.run", side_effect=terminate) as run:
            stop_server_process(
                process,
                executable_path=r"C:\forge\temp\server.exe",
                windows=True,
            )

        self.assertEqual(run.call_count, 2)
        self.assertEqual(process.returncode, 1)
        self.assertEqual(process.assert_timeout, 5)

    def test_smoke_process_cleanup_falls_back_when_windows_taskkill_fails(self):
        class FakeProcess:
            pid = 1234
            returncode = None

            def poll(self):
                return self.returncode

            def kill(self):
                self.returncode = -9

            def terminate(self):
                raise AssertionError("Windows cleanup should use kill as its fallback")

            def wait(self, timeout):
                self.assert_timeout = timeout
                return self.returncode

        process = FakeProcess()
        with patch("scripts.smoke_lsp.subprocess.run") as taskkill:
            stop_server_process(
                process,
                executable_path=r"C:\forge\temp\server.exe",
                windows=True,
            )

        self.assertEqual(taskkill.call_count, 2)
        self.assertEqual(process.returncode, -9)
        self.assertEqual(process.assert_timeout, 5)

    def test_windows_executable_cleanup_uses_an_exact_escaped_path(self):
        command = windows_executable_cleanup_command(
            r"C:\forge\O'Neil\docker-langserver.exe"
        )
        self.assertEqual(command[:3], ["powershell.exe", "-NoProfile", "-NonInteractive"])
        self.assertIn("O''Neil", command[-1])
        self.assertIn("docker-langserver.exe", command[-1])
        self.assertIn("ExecutablePath", command[-1])

    def test_smoke_process_cleanup_terminates_a_unix_server(self):
        class FakeProcess:
            pid = 4321
            returncode = None

            def poll(self):
                return self.returncode

            def kill(self):
                self.returncode = -9

            def terminate(self):
                self.returncode = -15

            def wait(self, timeout):
                self.assert_timeout = timeout
                return self.returncode

        process = FakeProcess()
        with patch("scripts.smoke_lsp.subprocess.run") as taskkill:
            stop_server_process(process, windows=False)

        taskkill.assert_not_called()
        self.assertEqual(process.returncode, -15)
        self.assertEqual(process.assert_timeout, 5)

    def test_ruby_gem_version_query_normalizes_windows_paths(self):
        command = ruby_gem_versions_command("ruby.exe", r"C:\forge\vendor")
        self.assertEqual(command[-1], "C:/forge/vendor")
        self.assertIn("specifications", command[4])

    def test_ruby_pack_builder_uses_the_discovered_bundler_command(self):
        tools = {"ruby": "ruby", "gem": "gem", "bundle": "bundle"}

        def run_command(command, **kwargs):
            if command[0] == "ruby" and "RUBY_VERSION" in command[-1]:
                return SimpleNamespace(stdout="3.4.13")
            if command[0] == "ruby" and "Gem.path" in command[-1]:
                return SimpleNamespace(stdout="/usr/lib/ruby/gems/3.4.0")
            if command[0] == "ruby" and "JSON.generate" in " ".join(command):
                return SimpleNamespace(stdout=json.dumps(RUBY_GEM_VERSIONS))
            return SimpleNamespace(stdout="")

        def copy_licenses(_gem_home, destination):
            destination.mkdir(parents=True)
            return 1

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "dist"
            output.mkdir()
            with (
                patch("scripts.build_native_packs.current_native_target", return_value="linux-x64"),
                patch("scripts.build_native_packs.shutil.which", side_effect=tools.get),
                patch("scripts.build_native_packs.subprocess.run", side_effect=run_command) as run,
                patch("scripts.build_native_packs.copy_ruby_gem_licenses", side_effect=copy_licenses),
                patch("scripts.build_native_packs.archive_payload"),
            ):
                artifact = build_ruby_pack(
                    "linux-x64", output, {"upstreamVersion": "0.26.11"}
                )

        self.assertEqual(artifact["id"], "ruby")
        commands = [call.args[0] for call in run.call_args_list]
        self.assertTrue(any(command[:2] == ["bundle", "lock"] for command in commands))
        self.assertTrue(any(command == ["bundle", "check"] for command in commands))

    def test_github_api_requests_use_a_ci_token_when_available(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "ci-test-token"}):
            with patch(
                "scripts.build_native_packs.urllib.request.urlopen",
                return_value=io.BytesIO(b"release metadata"),
            ) as open_url:
                self.assertEqual(
                    request_bytes("https://api.github.com/repos/example/project/releases/latest"),
                    b"release metadata",
                )

        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer ci-test-token")

    def test_github_token_is_not_sent_to_non_github_download_hosts(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "ci-test-token"}):
            with patch(
                "scripts.build_native_packs.urllib.request.urlopen",
                return_value=io.BytesIO(b"asset"),
            ) as open_url:
                self.assertEqual(
                    request_bytes("https://downloads.example.org/server.tar.gz"),
                    b"asset",
                )

        request = open_url.call_args.args[0]
        self.assertIsNone(request.get_header("Authorization"))

    def test_every_desktop_pack_uses_the_six_os_architecture_targets(self):
        self.assertEqual(
            set(TARGETS),
            {
                "linux-x64", "linux-arm64", "macos-x64", "macos-arm64",
                "windows-x64", "windows-arm64",
            },
        )
        for pack_id in (
            "rust", "markdown", "dockerfile", "cmake", "makefile", "php", "kotlin", "c-cpp"
        ):
            with self.subTest(pack=pack_id):
                self.assertEqual(set(ASSET_MAP[pack_id]), set(TARGETS))

    def test_rust_analyzer_has_native_assets_for_all_desktop_targets(self):
        self.assertEqual(
            set(ASSET_MAP["rust"]),
            {
                "linux-x64", "linux-arm64", "macos-x64", "macos-arm64",
                "windows-x64", "windows-arm64",
            },
        )

    def test_markdown_uses_all_upstream_targets_and_builds_the_windows_arm64_gap(self):
        self.assertEqual(set(ASSET_MAP["markdown"]), set(TARGETS))
        self.assertEqual(
            ASSET_MAP["markdown"]["macos-x64"],
            "markdown-oxide-v0.25.12-x86_64-apple-darwin.tar.gz",
        )
        self.assertEqual(ASSET_MAP["markdown"]["macos-arm64"], "markdown-oxide-v0.25.12-aarch64-apple-darwin.tar.gz")
        self.assertEqual(ASSET_MAP["markdown"]["windows-arm64"], "source-build")

    def test_kotlin_analyzer_uses_all_native_assets_and_builds_windows_arm64(self):
        self.assertEqual(set(ASSET_MAP["kotlin"]), set(TARGETS))
        self.assertEqual(
            ASSET_MAP["kotlin"]["windows-arm64"], "source-build"
        )
        self.assertEqual(
            ASSET_MAP["kotlin"]["linux-arm64"],
            "kotlin-analyzer-aarch64-unknown-linux-gnu.gz",
        )

    def test_clangd_wheels_cover_six_targets_with_pinned_hashes(self):
        self.assertEqual(CLANGD_VERSION, "23.1.7")
        self.assertEqual(set(CLANGD_WHEEL_ASSETS), set(TARGETS))
        self.assertEqual(set(CLANGD_WHEEL_SHA256), set(TARGETS))
        for target in TARGETS:
            with self.subTest(target=target):
                self.assertIn("clangd_bin-23.1.7", CLANGD_WHEEL_ASSETS[target])
                self.assertEqual(len(CLANGD_WHEEL_SHA256[target]), 64)

    def test_clangd_wheel_extractor_keeps_builtin_headers_and_license(self):
        linux_x64 = bytearray(20)
        linux_x64[:4] = b"\x7fELF"
        linux_x64[5] = 1
        struct.pack_into("<H", linux_x64, 18, 62)
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "clangd.whl"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("clangd_bin/data/bin/clangd", bytes(linux_x64))
                archive.writestr(
                    "clangd_bin/data/lib/clang/23/include/stddef.h", b"header"
                )
                archive.writestr(
                    "clangd_bin-23.1.7.dist-info/licenses/upstream/LICENSE.TXT",
                    b"LLVM license",
                )
            binary, resources, license_text = extract_clangd_wheel(
                archive_path, "linux-x64"
            )
        self.assertEqual(binary, bytes(linux_x64))
        self.assertEqual(resources, {"lib/clang/23/include/stddef.h": b"header"})
        self.assertEqual(license_text, b"LLVM license")

    def test_kotlin_launcher_preserves_forge_command_and_ignores_stdio_flag(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entrypoint = write_server_files(
                root, "kotlin", "linux-x64", "kotlin-lsp", b"kotlin server"
            )
            self.assertIn('exec "$SCRIPT_DIR/kotlin-analyzer"', (root / entrypoint).read_text())
            self.assertNotIn('"$@"', (root / entrypoint).read_text())
            self.assertEqual((root / "bin/kotlin-analyzer").read_bytes(), b"kotlin server")

    def test_go_servers_have_cross_compilation_targets_for_every_desktop_arch(self):
        self.assertEqual(set(GO_MODULES), {"go"})
        self.assertEqual(set(GO_TARGETS), set(TARGETS))
        self.assertEqual(GO_MODULES["go"], "golang.org/x/tools/gopls@v0.25.0")
        self.assertEqual(GO_LICENSE_OVERRIDES["github.com/segmentio/asm"], "MIT-0")
        self.assertEqual(go_target_environment("windows-arm64"), {
            "GOOS": "windows", "GOARCH": "arm64", "CGO_ENABLED": "0"
        })
        self.assertEqual(go_target_environment("macos-x64"), {
            "GOOS": "darwin", "GOARCH": "amd64", "CGO_ENABLED": "0"
        })

    def test_csharp_self_contained_pack_covers_all_runtime_identifiers(self):
        self.assertEqual(set(DOTNET_PACKS), {"csharp"})
        self.assertEqual(set(DOTNET_RUNTIME_IDS), set(TARGETS))
        self.assertEqual(DOTNET_RUNTIME_IDS["windows-arm64"], "win-arm64")
        self.assertEqual(DOTNET_RUNTIME_IDS["macos-x64"], "osx-x64")

    def test_csharp_source_extractor_materializes_internal_symlinks_safely(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "source.tar.gz"
            with tarfile.open(archive_path, "w:gz") as archive:
                for name, content in (
                    ("upstream/README.md", b"readme"),
                    ("upstream/LICENSE", b"MIT"),
                ):
                    info = tarfile.TarInfo(name)
                    info.size = len(content)
                    archive.addfile(info, io.BytesIO(content))
                link = tarfile.TarInfo("upstream/src/server/README.md")
                link.type = tarfile.SYMTYPE
                link.linkname = "../../README.md"
                archive.addfile(link)
            extracted = extract_csharp_source(archive_path, root / "extract")
            self.assertEqual((extracted / "src/server/README.md").read_text(), "readme")
            self.assertTrue((extracted / "LICENSE").is_file())

    def test_csharp_source_extractor_rejects_symlinks_outside_archive_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "source.tar.gz"
            with tarfile.open(archive_path, "w:gz") as archive:
                license_info = tarfile.TarInfo("upstream/LICENSE")
                license_info.size = 3
                archive.addfile(license_info, io.BytesIO(b"MIT"))
                link = tarfile.TarInfo("upstream/src/escape")
                link.type = tarfile.SYMTYPE
                link.linkname = "../../../outside"
                archive.addfile(link)
            with self.assertRaisesRegex(RuntimeError, "escapes its root"):
                extract_csharp_source(archive_path, root / "extract")

    def test_dotnet_license_collection_covers_published_dependencies_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            publish = root / "publish"
            packages = root / "nuget"
            licenses = root / "licenses"
            source.mkdir()
            publish.mkdir()
            package_directory = packages / "example.package" / "1.2.3"
            package_directory.mkdir(parents=True)
            (source / "LICENSE").write_text("C# server license")
            (publish / "ThirdPartyNotices.txt").write_text("Runtime notices")
            (publish / "CSharpLanguageServer.deps.json").write_text(json.dumps({
                "libraries": {"Example.Package/1.2.3": {"type": "package"}}
            }))
            assets_path = source / "src/CSharpLanguageServer/obj/project.assets.json"
            assets_path.parent.mkdir(parents=True)
            assets_path.write_text(json.dumps({
                "libraries": {
                    "Example.Package/1.2.3": {"type": "package"},
                    "BuildOnly/1.0": {"type": "package"},
                },
                "targets": {
                    "net10.0/linux-x64": {
                        "Example.Package/1.2.3": {"runtime": {"lib/net10/Example.dll": {}}},
                        "BuildOnly/1.0": {"build": {"build/BuildOnly.targets": {}}},
                    }
                },
            }))
            (package_directory / "Example.Package.nuspec").write_text(
                """<package><metadata>
                <license type="expression">MIT</license>
                <authors>Example Corp</authors><copyright>2024 Example Corp</copyright>
                </metadata></package>"""
            )
            license_html = """<h2>License text</h2><div class="optional-license-text"><p>MIT License</p>
            </div><div class="replaceable-license-text"><p>Copyright (c) &lt;year&gt;
            &lt;copyright holders&gt;</p></div><div class="optional-license-text">
            <p>Permission is hereby granted, free of charge, to any person obtaining
            a copy of this software and associated documentation files, to deal in
            the Software without restriction, including without limitation the rights
            to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
            copies of the Software, and to permit persons to whom the Software is
            furnished to do so, subject to the following conditions.</p></div><h2>Notice</h2>"""
            with patch("scripts.build_native_packs.request_bytes", return_value=license_html.encode()):
                count = collect_dotnet_licenses(source, publish, packages, licenses)
            self.assertEqual(count, 1)
            records = json.loads((licenses / "nuget-dependencies.json").read_text())
            self.assertEqual([record["name"] for record in records], ["Example.Package"])
            license_path = licenses / "nuget/Example.Package@1.2.3/LICENSE-Example.Package.txt"
            text = license_path.read_text()
            self.assertIn("Copyright (c) 2024 Example Corp", text)
            self.assertFalse((licenses / "nuget/BuildOnly@1.0/LICENSE-BuildOnly.txt").exists())
            self.assertEqual((licenses / "dotnet-ThirdPartyNotices.txt").read_text(), "Runtime notices")

    def test_java_servers_have_verified_runtime_assets_for_all_targets(self):
        self.assertEqual(set(JAVA_PACKS), {"java", "xml"})
        self.assertEqual(set(JAVA_RUNTIME_ASSETS), set(TARGETS))
        for target, asset in JAVA_RUNTIME_ASSETS.items():
            with self.subTest(target=target):
                self.assertRegex(asset["digest"], r"^sha256:[0-9a-f]{64}$")
                self.assertGreater(asset["size"], 200_000_000)
        self.assertEqual(JDTLS_ASSET["size"], 50_600_952)
        self.assertEqual(LEMMINX_ASSET["size"], 8_780_504)
        self.assertIn("jdk.compiler", JAVA_RUNTIME_MODULES)
        self.assertIn("jdk.jdi", JAVA_RUNTIME_MODULES)
        self.assertNotIn("--strip-native-commands", JAVA_RUNTIME_OPTIONS)
        self.assertIn("--compress=zip-6", JAVA_RUNTIME_OPTIONS)

    def test_ruby_lsp_is_pinned_for_all_six_native_targets(self):
        self.assertEqual(RUBY_PACKS, {"ruby": "0.26.11"})
        self.assertEqual(
            RUBY_GEM_VERSIONS,
            {
                "date": "3.5.1",
                "debug": "1.11.1",
                "erb": "6.0.1",
                "io-console": "0.8.2",
                "irb": "1.17.0",
                "logger": "1.7.0",
                "pp": "0.6.3",
                "prettyprint": "0.2.0",
                "rdoc": "7.2.0",
                "reline": "0.6.3",
                "stringio": "3.2.0",
                "tsort": "0.2.0",
                "language_server-protocol": "3.17.0.6",
                "prism": "1.9.0",
                "rbs": "4.1.3",
                "ruby-lsp": "0.26.11",
            },
        )

    def test_ruby_launcher_requires_a_supported_host_runtime_and_uses_pack_gems(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entrypoint = write_ruby_launcher(root, "linux-x64")
            launcher = (root / entrypoint).read_text()
            self.assertIn("Ruby 3.4.x is required", launcher)
            self.assertIn('export GEM_HOME="$SCRIPT_DIR/../vendor"', launcher)
            self.assertIn('if [ -f "$PWD/Gemfile" ]; then', launcher)
            self.assertIn('export BUNDLE_GEMFILE="$GEM_HOME/Gemfile"', launcher)
            self.assertIn('bundle exec "$RUBY" "$GEM_HOME/bin/ruby-lsp"', launcher)

            windows_root = root / "windows"
            windows_entrypoint = write_ruby_launcher(windows_root, "windows-arm64")
            windows_launcher = (windows_root / windows_entrypoint).read_text()
            self.assertIn("where ruby", windows_launcher)
            self.assertIn("Ruby 3.4.x is required", windows_launcher)
            self.assertIn('"%GEM_HOME%\\bin\\ruby-lsp"', windows_launcher)
            self.assertIn('if exist "%CD%\\Gemfile"', windows_launcher)
            self.assertIn('set "BUNDLE_GEMFILE=%GEM_HOME%\\Gemfile"', windows_launcher)

    def test_ruby_bundler_manifest_pins_the_packaged_gem_set(self):
        with tempfile.TemporaryDirectory() as temp:
            gemfile = write_ruby_bundle_manifest(Path(temp) / "vendor")
            contents = gemfile.read_text()
            self.assertIn('source "https://rubygems.org"', contents)
            for gem_name, version in RUBY_GEM_VERSIONS.items():
                with self.subTest(gem=gem_name):
                    self.assertIn(f'gem "{gem_name}", "= {version}"', contents)

    def test_ruby_license_collector_keeps_each_installed_gem_license(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            vendor = root / "vendor"
            gem_license = vendor / "gems" / "ruby-lsp-0.26.11" / "LICENSE.txt"
            gem_license.parent.mkdir(parents=True)
            gem_license.write_text("Ruby LSP MIT license")
            (vendor / "gems" / "ruby-lsp-0.26.11" / "lib").mkdir()
            (vendor / "gems" / "ruby-lsp-0.26.11" / "lib" / "server.rb").write_text("module Server; end")
            licenses = root / "licenses"
            self.assertEqual(copy_ruby_gem_licenses(vendor, licenses), 1)
            self.assertEqual(
                (licenses / "ruby-lsp-0.26.11/LICENSE.txt").read_text(),
                "Ruby LSP MIT license",
            )

            missing_vendor = root / "missing-vendor"
            missing_gem = missing_vendor / "gems" / "missing-license-1.0"
            missing_gem.mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError, "missing-license-1.0"):
                copy_ruby_gem_licenses(missing_vendor, root / "missing-licenses")

    def test_java_distribution_extractor_materializes_internal_links_and_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "jdtls.tar.gz"
            with tarfile.open(archive_path, "w:gz") as archive:
                root_info = tarfile.TarInfo("jdtls/")
                root_info.type = tarfile.DIRTYPE
                archive.addfile(root_info)
                file_info = tarfile.TarInfo("jdtls/plugins/launcher.jar")
                file_info.size = len(b"launcher")
                archive.addfile(file_info, io.BytesIO(b"launcher"))
                link = tarfile.TarInfo("jdtls/config_linux/launcher.jar")
                link.type = tarfile.SYMTYPE
                link.linkname = "../plugins/launcher.jar"
                archive.addfile(link)
            extracted = extract_java_distribution(archive_path, root / "extracted")
            self.assertEqual((extracted / "config_linux/launcher.jar").read_bytes(), b"launcher")

            bad_archive = root / "bad.tar.gz"
            with tarfile.open(bad_archive, "w:gz") as archive:
                bad = tarfile.TarInfo("jdtls/../../outside")
                bad.size = 1
                archive.addfile(bad, io.BytesIO(b"x"))
            with self.assertRaisesRegex(ValueError, "Unsafe archive path"):
                extract_java_distribution(bad_archive, root / "bad-extracted")

    def test_jdk_extractor_skips_a_safe_tar_root_dot_entry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "jdk.tar.gz"
            with tarfile.open(archive_path, "w:gz") as archive:
                dot = tarfile.TarInfo("./")
                dot.type = tarfile.DIRTYPE
                archive.addfile(dot)
                for name in ("./jdk/", "./jdk/bin/"):
                    directory = tarfile.TarInfo(name)
                    directory.type = tarfile.DIRTYPE
                    archive.addfile(directory)
                executable = tarfile.TarInfo("./jdk/bin/jlink")
                executable.mode = 0o755
                executable.size = len(b"jlink")
                archive.addfile(executable, io.BytesIO(b"jlink"))

            extracted = extract_jdk_archive(archive_path, root / "extracted", "macos-x64")
            self.assertEqual(extracted, root / "extracted/jdk")
            self.assertEqual((extracted / "bin/jlink").read_bytes(), b"jlink")

    def test_jdk_extractor_still_rejects_traversal_after_a_root_dot_entry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive_path = root / "unsafe-jdk.tar.gz"
            with tarfile.open(archive_path, "w:gz") as archive:
                dot = tarfile.TarInfo("./")
                dot.type = tarfile.DIRTYPE
                archive.addfile(dot)
                unsafe = tarfile.TarInfo("jdk/../../outside")
                unsafe.size = 1
                archive.addfile(unsafe, io.BytesIO(b"x"))

            with self.assertRaisesRegex(ValueError, "Unsafe archive path"):
                extract_jdk_archive(archive_path, root / "extracted", "macos-x64")

    def test_java_and_xml_launchers_use_packaged_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            linux_entry = write_java_launcher(root, "linux-x64")
            linux_text = (root / linux_entry).read_text()
            self.assertIn('"$RUNTIME/bin/java"', linux_text)
            self.assertIn('config_linux', linux_text)

            windows_root = root / "windows"
            windows_entry = write_java_launcher(windows_root, "windows-arm64")
            windows_text = (windows_root / windows_entry).read_text()
            self.assertIn("java.exe", windows_text)
            self.assertIn("config_win", windows_text)

            xml_root = root / "xml"
            xml_entry = write_lemminx_launcher(xml_root, "macos-arm64")
            xml_text = (xml_root / xml_entry).read_text()
            self.assertIn('"$SCRIPT_DIR/../runtime/bin/java"', xml_text)
            self.assertIn(' -jar "$SCRIPT_DIR/../server/lemminx.jar"', xml_text)

            windows_xml_root = root / "windows-xml"
            windows_xml_entry = write_lemminx_launcher(windows_xml_root, "windows-arm64")
            windows_xml_text = (windows_xml_root / windows_xml_entry).read_text()
            self.assertIn("-jar \"%~dp0..\\server\\lemminx.jar\"", windows_xml_text)

    def test_lemminx_license_extractor_keeps_upstream_and_dependency_notices(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            jar_path = root / "lemminx.jar"
            with zipfile.ZipFile(jar_path, "w") as archive:
                archive.writestr("META-INF/LICENSE", b"EPL-2.0 license text")
                archive.writestr("license/NOTICE", b"Third party notices")
                archive.writestr("org/example/Server.class", b"class")
            output = root / "licenses"
            self.assertEqual(copy_lemminx_licenses(jar_path, output), 2)
            self.assertEqual((output / "META-INF/LICENSE").read_bytes(), b"EPL-2.0 license text")
            self.assertEqual((output / "license/NOTICE").read_bytes(), b"Third party notices")

    def test_jdtls_license_collector_extracts_nested_jar_notices(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            server = root / "server"
            server.mkdir()
            jar_path = server / "plugins" / "org.example.demo_1.0.jar"
            jar_path.parent.mkdir()
            with zipfile.ZipFile(jar_path, "w") as archive:
                archive.writestr("META-INF/LICENSE.txt", b"Apache license")
                archive.writestr("about.html", b"Bundle license summary")
                archive.writestr("about_files/NOTICE", b"Third party notice")
                archive.writestr("org/example/Code.class", b"bytecode")
            output = root / "licenses"
            self.assertEqual(copy_java_distribution_licenses(server, output), 3)
            self.assertEqual(
                (output / "plugins/org.example.demo_1.0.jar/META-INF/LICENSE.txt").read_bytes(),
                b"Apache license",
            )
            self.assertEqual(
                (output / "plugins/org.example.demo_1.0.jar/about_files/NOTICE").read_bytes(),
                b"Third party notice",
            )

    def test_node_pack_definitions_cover_each_cataloged_javascript_server(self):
        self.assertEqual(
            set(NODE_PACKAGES),
            {"typescript", "json", "html", "css", "python", "yaml", "shellscript", "sql"},
        )
        self.assertEqual(NODE_PACKAGES["sql"]["package"], "sql-language-server")
        self.assertEqual(NODE_PACKAGES["sql"]["version"], "1.7.1")
        self.assertIn(
            "vscode-languageserver-protocol@3.17.5",
            NODE_PACKAGES["sql"]["extra_packages"],
        )
        self.assertEqual(
            node_package_overrides("windows-arm64", NODE_PACKAGES["sql"]),
            {"sqlite3": {"node-gyp": "13.2.0"}},
        )
        self.assertEqual(
            node_package_overrides("windows-x64", NODE_PACKAGES["sql"]),
            {},
        )
        self.assertNotIn(
            "node-gyp@13.2.0",
            node_package_specifications("windows-arm64", NODE_PACKAGES["sql"]),
        )
        self.assertEqual(set(NODE_RUNTIME_ASSETS), set(TARGETS))
        self.assertEqual(node_asset_name("windows-arm64"), "node-v22.24.0-win-arm64.zip")
        # TypeScript 7 removes the tsserver API required by this LSP server.
        self.assertEqual(NODE_PACKAGES["typescript"]["extra_packages"], ["typescript@5.9.3"])

    def test_windows_arm64_sql_pack_writes_nested_node_gyp_override(self):
        with tempfile.TemporaryDirectory() as temp:
            out_dir = Path(temp)

            def fake_install(app_directory, package_specifications):
                self.assertEqual(
                    package_specifications,
                    [
                        "sql-language-server@1.7.1",
                        "vscode-languageserver-protocol@3.17.5",
                    ],
                )
                manifest = json.loads((app_directory / "package.json").read_text())
                self.assertEqual(
                    manifest["overrides"],
                    {"sqlite3": {"node-gyp": "13.2.0"}},
                )
                entrypoint = (
                    app_directory
                    / "node_modules/sql-language-server/npm_bin/cli.js"
                )
                entrypoint.parent.mkdir(parents=True)
                entrypoint.write_text("server")

            with patch.object(pack_builder, "install_npm_package", fake_install):
                app_cache = cached_npm_application(
                    "sql", "windows-arm64", out_dir, NODE_PACKAGES["sql"]
                )

            manifest = json.loads((app_cache / "package.json").read_text())
            self.assertEqual(
                manifest["overrides"],
                {"sqlite3": {"node-gyp": "13.2.0"}},
            )

    def test_node_launchers_use_the_packaged_runtime_on_each_os(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            linux_entrypoint = write_node_launcher(
                root,
                "linux-x64",
                "yaml-language-server",
                "yaml-language-server",
                "bin/yaml-language-server",
            )
            self.assertIn(
                '"$SCRIPT_DIR/../runtime/node"',
                (root / linux_entrypoint).read_text(),
            )

            windows_root = root / "windows"
            windows_entrypoint = write_node_launcher(
                windows_root,
                "windows-arm64",
                "yaml-language-server",
                "yaml-language-server",
                "bin/yaml-language-server",
            )
            self.assertIn(
                '"%~dp0..\\runtime\\node.exe"',
                (windows_root / windows_entrypoint).read_text(),
            )

            (root / "app").mkdir()
            typescript_entrypoint = write_node_launcher(
                root,
                "linux-x64",
                "typescript-language-server",
                "typescript-language-server",
                "lib/cli.mjs",
            )
            self.assertIn(
                "forge-typescript-proxy.mjs",
                (root / typescript_entrypoint).read_text(),
            )
            self.assertIn("tsserver.fallbackPath", typescript_proxy_source())

    def test_sql_launcher_redirects_upstream_console_output_away_from_lsp_stdout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "app").mkdir()
            entrypoint = write_node_launcher(
                root,
                "linux-x64",
                "sql-language-server",
                "sql-language-server",
                "npm_bin/cli.js",
            )
            self.assertIn("forge-sql-proxy.cjs", (root / entrypoint).read_text())
            proxy = (root / "app/forge-sql-proxy.cjs").read_text()
            self.assertIn("console.time = () => {}", proxy)
            self.assertIn("console.log = (...args) => console.error(...args)", proxy)
            self.assertIn("npm_bin/cli.js", proxy)

    def test_npm_license_collector_records_production_notices(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "node_modules/example"
            package.mkdir(parents=True)
            (package / "package.json").write_text(
                json.dumps(
                    {
                        "name": "example",
                        "version": "1.2.3",
                        "licenses": [{"type": "MIT", "url": "https://example.test/license"}],
                    }
                )
            )
            (package / "LICENSE").write_text("Example MIT license")
            nested = package / "cjs"
            nested.mkdir()
            (nested / "package.json").write_text(json.dumps({"type": "commonjs"}))
            legacy_package = root / "node_modules/legacy-mit"
            legacy_package.mkdir(parents=True)
            (legacy_package / "package.json").write_text(
                json.dumps({"name": "legacy-mit", "version": "0.0.1"})
            )
            (legacy_package / "LICENSE").write_text("(The MIT License)\nMIT grants rights.")
            license_root = root / "licenses"
            self.assertEqual(collect_npm_licenses(root / "node_modules", license_root), 2)
            self.assertEqual(
                (license_root / "npm/example@1.2.3/LICENSE").read_text(),
                "Example MIT license",
            )
            records = json.loads((license_root / "npm-dependencies.json").read_text())
            self.assertEqual(
                {record["name"]: record["license"] for record in records},
                {"example": "MIT", "legacy-mit": "MIT"},
            )

    def test_markdown_windows_arm64_source_build_caps_upstream_lints_as_warnings(self):
        with patch.dict(os.environ, {"RUSTFLAGS": "-C target-cpu=generic"}):
            environment = pack_builder.source_build_environment("markdown", "windows-arm64")

        self.assertEqual(
            environment["RUSTFLAGS"],
            "-C target-cpu=generic --cap-lints=warn",
        )

    def test_other_source_builds_leave_rust_flags_unchanged(self):
        with patch.dict(os.environ, {"RUSTFLAGS": "-C target-cpu=generic"}):
            environment = pack_builder.source_build_environment("kotlin", "windows-arm64")

        self.assertEqual(environment["RUSTFLAGS"], "-C target-cpu=generic")

    def test_php_pack_has_a_source_build_path_for_the_windows_arm64_release_gap(self):
        catalog = json.loads((Path(__file__).resolve().parents[1] / "catalog.json").read_text())
        php = next(pack for pack in catalog["packs"] if pack["id"] == "php")
        self.assertEqual(php["upstream"], "https://github.com/jorgsowa/php-lsp")
        self.assertEqual(php["license"], "MIT")
        self.assertEqual(php.get("packagingStatus"), "ready")
        self.assertEqual(set(ASSET_MAP["php"]), set(TARGETS))
        self.assertEqual(ASSET_MAP["php"]["windows-arm64"], "source-build")
        self.assertEqual(php["upstreamVersion"], "v0.34.0")

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entrypoint = write_server_files(
                root, "php", "linux-x64", "intelephense", b"php server"
            )
            self.assertEqual(entrypoint, "bin/intelephense")
            self.assertIn('exec "$SCRIPT_DIR/php-lsp"', (root / entrypoint).read_text())
            self.assertEqual((root / "bin/php-lsp").read_bytes(), b"php server")

            windows = root / "windows"
            entrypoint = write_server_files(
                windows, "php", "windows-arm64", "intelephense", b"arm server"
            )
            launcher = (windows / entrypoint).read_text()
            self.assertIn('"%~dp0php-lsp.exe"', launcher)
            self.assertNotIn("%*", launcher)
            self.assertEqual(
                (windows / "bin/php-lsp.exe").read_bytes(), b"arm server"
            )

    def test_archive_paths_reject_absolute_and_parent_traversal(self):
        for path in ("/etc/passwd", "../escape", "bin/../../escape", "C:\\Windows\\x"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                safe_relative_path(path)

    @unittest.skipIf(os.name == "nt", "symlink creation is not enabled on all Windows runners")
    def test_archiver_skips_npm_bin_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            (root / "bin").mkdir(parents=True)
            real_file = root / "bin/server.js"
            real_file.write_text("server")
            (root / "bin/server-link").symlink_to(real_file.name)
            archive_path = Path(temp) / "pack.tar.gz"
            archive_payload(root, archive_path, "tar.gz")
            import tarfile

            with tarfile.open(archive_path, "r:gz") as archive:
                self.assertEqual(archive.getnames(), ["bin/server.js"])

    def test_pack_archives_keep_the_command_and_license_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            command = root / "bin" / "rust-analyzer"
            license_file = root / "licenses" / "LICENSE-MIT"
            command.parent.mkdir(parents=True)
            license_file.parent.mkdir(parents=True)
            command.write_bytes(b"binary")
            license_file.write_text("MIT")
            command.chmod(0o755)

            archive_path = Path(temp) / "pack.tar.gz"
            archive_payload(root, archive_path, "tar.gz")

            import tarfile

            with tarfile.open(archive_path, "r:gz") as archive:
                self.assertEqual(
                    set(archive.getnames()),
                    {"bin/rust-analyzer", "licenses/LICENSE-MIT"},
                )
                if os.name != "nt":
                    self.assertTrue(archive.getmember("bin/rust-analyzer").mode & 0o111)

    def test_cmake_launcher_adapts_forge_command_to_neocmakelsp_stdio_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            staging = Path(temp)
            linux_entrypoint = write_server_files(
                staging, "cmake", "linux-x64", "cmake-language-server", b"binary"
            )
            linux_launcher = staging / linux_entrypoint
            if os.name != "nt":
                self.assertTrue(linux_launcher.stat().st_mode & 0o111)
            self.assertIn('"$SCRIPT_DIR/neocmakelsp" stdio "$@"', linux_launcher.read_text())
            linux_binary = staging / "bin/neocmakelsp"
            if os.name != "nt":
                self.assertTrue(linux_binary.stat().st_mode & 0o111)
            self.assertEqual(linux_binary.read_bytes(), b"binary")

            windows_root = Path(temp) / "windows"
            windows_entrypoint = write_server_files(
                windows_root,
                "cmake",
                "windows-arm64",
                "cmake-language-server",
                b"arm binary",
            )
            launcher = (windows_root / windows_entrypoint).read_text()
            self.assertIn('"%~dp0neocmakelsp.exe" stdio %*', launcher)
            self.assertEqual(
                (windows_root / "bin/neocmakelsp.exe").read_bytes(), b"arm binary"
            )

    def test_markdown_launcher_keeps_forge_command_and_ignores_legacy_server_arg(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            entrypoint = write_server_files(
                root, "markdown", "linux-x64", "marksman", b"markdown binary"
            )
            launcher = (root / entrypoint).read_text()
            self.assertIn('exec "$SCRIPT_DIR/markdown-oxide"', launcher)
            self.assertNotIn('"$@"', launcher)

            windows_root = root / "windows"
            windows_entrypoint = write_server_files(
                windows_root,
                "markdown",
                "windows-arm64",
                "marksman",
                b"arm binary",
            )
            windows_launcher = (windows_root / windows_entrypoint).read_text()
            self.assertIn('"%~dp0markdown-oxide.exe"', windows_launcher)
            self.assertNotIn("%*", windows_launcher)

    def test_binary_target_validation_reads_elf_pe_and_universal_macho_headers(self):
        linux_arm64 = bytearray(20)
        linux_arm64[:4] = b"\x7fELF"
        linux_arm64[5] = 1
        struct.pack_into("<H", linux_arm64, 18, 183)
        validate_binary_target(bytes(linux_arm64), "linux-arm64")
        self.assertEqual(binary_architectures(bytes(linux_arm64)), ("elf", {"arm64"}))

        windows_x64 = bytearray(70)
        windows_x64[:2] = b"MZ"
        struct.pack_into("<I", windows_x64, 0x3C, 64)
        windows_x64[64:68] = b"PE\0\0"
        struct.pack_into("<H", windows_x64, 68, 0x8664)
        validate_binary_target(bytes(windows_x64), "windows-x64")

        universal_macos = bytearray(48)
        universal_macos[:4] = b"\xca\xfe\xba\xbe"
        struct.pack_into(">I", universal_macos, 4, 2)
        struct.pack_into(">I", universal_macos, 8, 0x01000007)
        struct.pack_into(">I", universal_macos, 28, 0x0100000C)
        self.assertEqual(
            binary_architectures(bytes(universal_macos)),
            ("macho", {"x64", "arm64"}),
        )
        validate_binary_target(bytes(universal_macos), "macos-arm64")

    def test_binary_target_validation_rejects_wrong_architecture(self):
        linux_x64 = bytearray(20)
        linux_x64[:4] = b"\x7fELF"
        linux_x64[5] = 1
        struct.pack_into("<H", linux_x64, 18, 62)
        with self.assertRaisesRegex(ValueError, "requires arm64"):
            validate_binary_target(bytes(linux_x64), "linux-arm64")

    def test_manifest_includes_available_assets_and_sha256(self):
        with tempfile.TemporaryDirectory() as temp:
            artifacts = []
            for target in TARGETS:
                suffix = ".zip" if target.startswith("windows-") else ".tar.gz"
                asset = Path(temp) / f"forge-lsp-rust-{target}{suffix}"
                self._write_valid_rust_archive(asset, target)
                artifacts.append(
                    {
                        "id": "rust",
                        "target": target,
                        "serverVersion": "2026-12-14",
                        "archive": asset.name,
                        "entrypoint": "bin/rust-analyzer.exe"
                        if target.startswith("windows-")
                        else "bin/rust-analyzer",
                    }
                )
            index = {"packs": artifacts}
            (Path(temp) / "index.json").write_text(json.dumps(index))

            manifest = build_manifest(
                repository="BananaBrosHQ/forge-language-servers",
                release_version="0.1.0",
                index_path=Path(temp) / "index.json",
                asset_directory=Path(temp),
            )

            rust = next(pack for pack in manifest["packs"] if pack["id"] == "rust")
            self.assertEqual(rust["assets"]["linux-x64"]["entrypoint"], "bin/rust-analyzer")
            self.assertEqual(
                rust["assets"]["linux-x64"]["url"],
                "https://github.com/BananaBrosHQ/forge-language-servers/releases/download/v0.1.0/forge-lsp-rust-linux-x64.tar.gz",
            )
            self.assertEqual(len(rust["assets"]["linux-x64"]["sha256"]), 64)
            self.assertEqual(rust["license"], "MIT OR Apache-2.0")
            self.assertNotIn("php", {pack["id"] for pack in manifest["packs"]})

    def test_manifest_rejects_a_ready_pack_with_a_missing_target(self):
        with tempfile.TemporaryDirectory() as temp:
            asset = Path(temp) / "forge-lsp-rust-linux-x64.tar.gz"
            self._write_valid_rust_archive(asset, "linux-x64")
            index_path = Path(temp) / "index.json"
            index_path.write_text(
                json.dumps(
                    {
                        "packs": [
                            {
                                "id": "rust",
                                "target": "linux-x64",
                                "serverVersion": "2026-12-14",
                                "archive": asset.name,
                                "entrypoint": "bin/rust-analyzer",
                            }
                        ]
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "incomplete target matrix"):
                build_manifest(
                    repository="BananaBrosHQ/forge-language-servers",
                    release_version="0.2.0",
                    index_path=index_path,
                    asset_directory=Path(temp),
                )

    def test_manifest_rejects_archive_without_entrypoint_or_license(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "payload"
            (root / "bin").mkdir(parents=True)
            (root / "bin/other").write_text("not the entrypoint")
            (root / "licenses").mkdir()
            (root / "licenses/LICENSE-MIT").write_text("MIT")
            archive = Path(temp) / "pack.tar.gz"
            archive_payload(root, archive, "tar.gz")
            with self.assertRaisesRegex(ValueError, "missing its entrypoint"):
                validate_archive(archive, "tar.gz", "linux-x64", "bin/rust-analyzer")

    def test_target_index_merge_requires_all_platforms_and_rejects_wrong_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for target in TARGETS:
                (root / f"build-index-{target}.json").write_text(
                    json.dumps(
                        {
                            "packs": [
                                {"id": "rust", "target": target, "archive": f"{target}.tar.gz"}
                            ]
                        }
                    )
                )
            self.assertEqual(len(merge(root)["packs"]), len(TARGETS))

            (root / "build-index-windows-arm64.json").write_text(
                json.dumps(
                    {
                        "packs": [
                            {"id": "rust", "target": "linux-x64", "archive": "wrong.tar.gz"}
                        ]
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "unexpected target"):
                merge(root)

    @staticmethod
    def _write_valid_rust_archive(archive: Path, target: str) -> None:
        root = archive.parent / (archive.stem + "-payload")
        binary = root / "bin" / ("rust-analyzer.exe" if target.startswith("windows-") else "rust-analyzer")
        binary.parent.mkdir(parents=True)
        binary.write_bytes(f"verified test pack {target}".encode())
        licenses = root / "licenses"
        licenses.mkdir()
        license_file = licenses / "LICENSE-MIT"
        license_file.write_text("MIT")
        if target.startswith("windows-"):
            archive_payload(root, archive, "zip")
            return

        with tarfile.open(archive, "w:gz") as output:
            for path in (binary, license_file):
                info = tarfile.TarInfo(path.relative_to(root).as_posix())
                content = path.read_bytes()
                info.size = len(content)
                info.mode = 0o755 if path == binary else 0o644
                output.addfile(info, io.BytesIO(content))


if __name__ == "__main__":
    unittest.main()
