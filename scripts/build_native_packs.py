#!/usr/bin/env python3
"""Fetch and package upstream native language servers for desktop targets."""

import argparse
import hashlib
from html.parser import HTMLParser
import http.client
import gzip
import io
import json
import os
import platform
import re
import shutil
import subprocess
import stat
import struct
import tarfile
import tempfile
import time
import xml.etree.ElementTree as ET
import urllib.request
import urllib.parse
import urllib.error
import zipfile
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "Forge-Language-Server-Packs/1"
TARGETS = (
    "linux-x64",
    "linux-arm64",
    "macos-x64",
    "macos-arm64",
    "windows-x64",
    "windows-arm64",
)
GO_TARGETS = TARGETS
GO_MODULES = {
    "go": "golang.org/x/tools/gopls@v0.25.0",
}
GO_LICENSES_VERSION = "v2.0.1"
GO_LICENSE_OVERRIDES = {
    "github.com/segmentio/asm": "MIT-0",
}
CSHARP_VERSION = "0.28.0"
CSHARP_REPOSITORY = "razzmatazz/csharp-language-server"
CSHARP_COMMIT = "72671fc7fa810c158864e72485db68e8b9b25c3d"
DOTNET_PACKS = {"csharp": CSHARP_VERSION}
DOTNET_LICENSE_URL_OVERRIDES = {
    "fsharp.control.asyncseq/3.2.1":
        "https://raw.githubusercontent.com/fsprojects/FSharp.Control.AsyncSeq/main/LICENSE.md",
}
DOTNET_RUNTIME_IDS = {
    "linux-x64": "linux-x64",
    "linux-arm64": "linux-arm64",
    "macos-x64": "osx-x64",
    "macos-arm64": "osx-arm64",
    "windows-x64": "win-x64",
    "windows-arm64": "win-arm64",
}
JDTLS_VERSION = "1.64.0"
JDTLS_BUILD = "202612071418"
JDTLS_ASSET = {
    "name": f"jdt-language-server-{JDTLS_VERSION}-{JDTLS_BUILD}.tar.gz",
    "browser_download_url": (
        "https://download.eclipse.org/jdtls/milestones/1.64.0/"
        f"jdt-language-server-{JDTLS_VERSION}-{JDTLS_BUILD}.tar.gz"
    ),
    "digest": "sha256:3621cbc4649c676873676bfde8bcf07bf3ed08da19e04bd98ab8aff5debdf6fd",
    "size": 50600952,
}
LEMMINX_VERSION = "0.31.2"
LEMMINX_ASSET = {
    "name": "org.eclipse.lemminx-uber.jar",
    "browser_download_url": (
        "https://download.eclipse.org/lemminx/releases/0.31.2/"
        "org.eclipse.lemminx-uber.jar"
    ),
    "digest": "sha256:f4fde164e785c635e5f86361dbf4b993bfe2c5f83fdb52891d058b7dfc9bcfc8",
    "size": 8780504,
}
JAVA_RUNTIME_VERSION = "25.0.5.1-1"
JAVA_RUNTIME_ASSETS = {
    "linux-x64": {
        "name": "microsoft-jdk-25.0.5.1-linux-x64.tar.gz",
        "browser_download_url": "https://aka.ms/download-jdk/microsoft-jdk-25.0.5.1-1-linux-x64.tar.gz",
        "digest": "sha256:324a459d9263a8d4dfb8984ab951cf85808c3a67cfc26d015ae691dea36980c3",
        "size": 224674521,
    },
    "linux-arm64": {
        "name": "microsoft-jdk-25.0.5.1-linux-aarch64.tar.gz",
        "browser_download_url": "https://aka.ms/download-jdk/microsoft-jdk-25.0.5.1-1-linux-aarch64.tar.gz",
        "digest": "sha256:bae16f414b940455a6642580e3ba1d24f27e043892ead6cdfb5641332f6ce60d",
        "size": 222518805,
    },
    "macos-x64": {
        "name": "microsoft-jdk-25.0.5.1-macos-x64.tar.gz",
        "browser_download_url": "https://aka.ms/download-jdk/microsoft-jdk-25.0.5.1-1-macos-x64.tar.gz",
        "digest": "sha256:76b22f67a81801b9ea3d2d3f4805a26dd49dd97ac213e838593d492a3fe6ec70",
        "size": 220030271,
    },
    "macos-arm64": {
        "name": "microsoft-jdk-25.0.5.1-macos-aarch64.tar.gz",
        "browser_download_url": "https://aka.ms/download-jdk/microsoft-jdk-25.0.5.1-1-macos-aarch64.tar.gz",
        "digest": "sha256:30a242c5235b7c2a864c3a37ccc0418cc040232db283a175a8908f727678c25a",
        "size": 217362541,
    },
    "windows-x64": {
        "name": "microsoft-jdk-25.0.5.1-windows-x64.zip",
        "browser_download_url": "https://aka.ms/download-jdk/microsoft-jdk-25.0.5.1-1-windows-x64.zip",
        "digest": "sha256:0c5f4cbd780990d48727d7b65a7be042936548938b286587748f1c71415cf8ee",
        "size": 221478876,
    },
    "windows-arm64": {
        "name": "microsoft-jdk-25.0.5.1-windows-aarch64.zip",
        "browser_download_url": "https://aka.ms/download-jdk/microsoft-jdk-25.0.5.1-1-windows-aarch64.zip",
        "digest": "sha256:7d1489ade6ba540211efe5a288c73e8315584d5023da1d2a341428ad15640c9c",
        "size": 216477474,
    },
}
JAVA_RUNTIME_MODULES = (
    "java.se,jdk.compiler,jdk.jdi,jdk.unsupported,jdk.crypto.ec,"
    "jdk.zipfs,jdk.localedata,jdk.jfr,jdk.management,jdk.management.agent"
)
JAVA_RUNTIME_OPTIONS = (
    "--bind-services",
    "--strip-debug",
    "--no-man-pages",
    "--no-header-files",
    "--compress=zip-6",
)
JAVA_PACKS = {"java": JDTLS_VERSION, "xml": LEMMINX_VERSION}
RUBY_PACKS = {"ruby": "0.26.11"}
RUBY_GEM_VERSIONS = {
    "date": "3.5.1",
    "debug": "1.11.1",
    "erb": "6.0.1",
    "io-console": "0.8.2",
    "irb": "1.17.0",
    "logger": "1.7.0",
    "pp": "0.6.3",
    "prettyprint": "0.2.0",
    "tsort": "0.2.0",
    "rdoc": "7.2.0",
    "reline": "0.6.3",
    "stringio": "3.2.0",
    "language_server-protocol": "3.17.0.6",
    "prism": "1.9.0",
    "rbs": "4.1.3",
    "ruby-lsp": RUBY_PACKS["ruby"],
}
CLANGD_LLVM_REPOSITORY = "llvm/llvm-project"
CLANGD_VERSION = "23.1.7"
CLANGD_WHEEL_ASSETS = {
    "linux-x64": "clangd_bin-23.1.7-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.musllinux_1_1_x86_64.whl",
    "linux-arm64": "clangd_bin-23.1.7-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.musllinux_1_1_aarch64.whl",
    "macos-x64": "clangd_bin-23.1.7-py3-none-macosx_11_0_x86_64.whl",
    "macos-arm64": "clangd_bin-23.1.7-py3-none-macosx_11_0_arm64.whl",
    "windows-x64": "clangd_bin-23.1.7-py3-none-win_amd64.whl",
    "windows-arm64": "clangd_bin-23.1.7-py3-none-win_arm64.whl",
}
CLANGD_WHEEL_SHA256 = {
    "linux-x64": "efc68484b630abdc0ff95910f3d330dd61615e09177c47de85130f6536728628",
    "linux-arm64": "2aa9bb005d9f666dac0e7fbe6524a518026f2f3b6da970222fde506cb48bc5bc",
    "macos-x64": "818c752e508a9ac3ac8097b1e955d47eb37160e6ac8ff9a20bf60a3141b4b13e",
    "macos-arm64": "010885ac4d16a8122a811404bfbb57599f22e214c7c5752d8c57385951f33c81",
    "windows-x64": "d6e04d3a796a005200f7f9c2e157f4fb24a910704e0cea20fb5b9ea65d5b405f",
    "windows-arm64": "84f90f7f50319711a87558f3a2f0a43b61ffc14a97299d7309d746fe1065f1c3",
}
NODE_RUNTIME_VERSION = "v22.24.0"
NODE_RUNTIME_ASSETS = {
    "linux-x64": ("linux-x64", "node"),
    "linux-arm64": ("linux-arm64", "node"),
    "macos-x64": ("darwin-x64", "node"),
    "macos-arm64": ("darwin-arm64", "node"),
    "windows-x64": ("win-x64", "node.exe"),
    "windows-arm64": ("win-arm64", "node.exe"),
}
NODE_PACKAGES = {
    "typescript": {
        "package": "typescript-language-server",
        "version": "6.1.0",
        "command": "typescript-language-server",
        "bin": "lib/cli.mjs",
        "extra_packages": ["typescript@5.9.3"],
    },
    "json": {
        "package": "vscode-langservers-extracted",
        "version": "4.10.0",
        "command": "vscode-json-language-server",
        "bin": "bin/vscode-json-language-server",
    },
    "html": {
        "package": "vscode-langservers-extracted",
        "version": "4.10.0",
        "command": "vscode-html-language-server",
        "bin": "bin/vscode-html-language-server",
    },
    "css": {
        "package": "vscode-langservers-extracted",
        "version": "4.10.0",
        "command": "vscode-css-language-server",
        "bin": "bin/vscode-css-language-server",
    },
    "python": {
        "package": "pyright",
        "version": "1.1.414",
        "command": "pyright-langserver",
        "bin": "langserver.index.js",
    },
    "yaml": {
        "package": "yaml-language-server",
        "version": "2.0.0",
        "command": "yaml-language-server",
        "bin": "bin/yaml-language-server",
    },
    "shellscript": {
        "package": "bash-language-server",
        "version": "5.8.1",
        "command": "bash-language-server",
        "bin": "out/cli.js",
    },
    "sql": {
        "package": "sql-language-server",
        "version": "1.7.1",
        "command": "sql-language-server",
        "bin": "npm_bin/cli.js",
        "extra_packages": ["vscode-languageserver-protocol@3.17.5"],
        "target_npm_overrides": {
            "windows-arm64": {"sqlite3": {"node-gyp": "13.2.0"}}
        },
    },
}
REPOSITORIES = {
    "rust": "rust-lang/rust-analyzer",
    "markdown": "Feel-ix-343/markdown-oxide",
    "dockerfile": "docker/docker-language-server",
    "cmake": "neocmakelsp/neocmakelsp",
    "makefile": "owenrumney/make-ls",
    "php": "jorgsowa/php-lsp",
    "kotlin": "bash-spbu/kotlin-analyzer",
    "c-cpp": "clangd/clangd",
}
ASSET_MAP = {
    "rust": {
        "linux-x64": "rust-analyzer-x86_64-unknown-linux-gnu.gz",
        "linux-arm64": "rust-analyzer-aarch64-unknown-linux-gnu.gz",
        "macos-x64": "rust-analyzer-x86_64-apple-darwin.gz",
        "macos-arm64": "rust-analyzer-aarch64-apple-darwin.gz",
        "windows-x64": "rust-analyzer-x86_64-pc-windows-msvc.zip",
        "windows-arm64": "rust-analyzer-aarch64-pc-windows-msvc.zip",
    },
    "markdown": {
        "linux-x64": "markdown-oxide-v0.25.12-x86_64-unknown-linux-gnu.tar.gz",
        "linux-arm64": "markdown-oxide-v0.25.12-aarch64-unknown-linux-gnu.tar.gz",
        "macos-x64": "markdown-oxide-v0.25.12-x86_64-apple-darwin.tar.gz",
        "macos-arm64": "markdown-oxide-v0.25.12-aarch64-apple-darwin.tar.gz",
        "windows-x64": "markdown-oxide-v0.25.12-x86_64-pc-windows-gnu.zip",
        "windows-arm64": "source-build",
    },
    "dockerfile": {
        "linux-x64": "docker-language-server-linux-amd64-v0.20.2",
        "linux-arm64": "docker-language-server-linux-arm64-v0.20.2",
        "macos-x64": "docker-language-server-darwin-amd64-v0.20.2",
        "macos-arm64": "docker-language-server-darwin-arm64-v0.20.2",
        "windows-x64": "docker-language-server-windows-amd64-v0.20.2.exe",
        "windows-arm64": "docker-language-server-windows-arm64-v0.20.2.exe",
    },
    "cmake": {
        "linux-x64": "neocmakelsp-x86_64-unknown-linux-gnu.tar.gz",
        "linux-arm64": "neocmakelsp-aarch64-unknown-linux-gnu.tar.gz",
        "macos-x64": "neocmakelsp-universal-apple-darwin.tar.gz",
        "macos-arm64": "neocmakelsp-universal-apple-darwin.tar.gz",
        "windows-x64": "neocmakelsp-x86_64-pc-windows-msvc.zip",
        "windows-arm64": "neocmakelsp-aarch64-pc-windows-msvc.zip",
    },
    "makefile": {
        "linux-x64": "make-ls_linux_amd64.tar.gz",
        "linux-arm64": "make-ls_linux_arm64.tar.gz",
        "macos-x64": "make-ls_darwin_amd64.tar.gz",
        "macos-arm64": "make-ls_darwin_arm64.tar.gz",
        "windows-x64": "make-ls_windows_amd64.zip",
        "windows-arm64": "make-ls_windows_arm64.zip",
    },
    "php": {
        "linux-x64": "php-lsp-x86_64-unknown-linux-gnu.tar.gz",
        "linux-arm64": "php-lsp-aarch64-unknown-linux-gnu.tar.gz",
        "macos-x64": "php-lsp-x86_64-apple-darwin.tar.gz",
        "macos-arm64": "php-lsp-aarch64-apple-darwin.tar.gz",
        "windows-x64": "php-lsp-x86_64-pc-windows-msvc.zip",
        "windows-arm64": "source-build",
    },
    "kotlin": {
        "linux-x64": "kotlin-analyzer-x86_64-unknown-linux-gnu.gz",
        "linux-arm64": "kotlin-analyzer-aarch64-unknown-linux-gnu.gz",
        "macos-x64": "kotlin-analyzer-x86_64-apple-darwin.gz",
        "macos-arm64": "kotlin-analyzer-aarch64-apple-darwin.gz",
        "windows-x64": "kotlin-analyzer-x86_64-pc-windows-msvc.gz",
        "windows-arm64": "source-build",
    },
    "c-cpp": {
        target: filename for target, filename in CLANGD_WHEEL_ASSETS.items()
    },
}

LICENSE_NAMES = {
    "rust": ("LICENSE-APACHE", "LICENSE-MIT"),
}


def safe_relative_path(value: str) -> PurePosixPath:
    normalized = value.replace("\\", "/")
    path = PurePosixPath(normalized)
    components = normalized.split("/")
    if (
        not normalized
        or "\0" in normalized
        or path.is_absolute()
        or any(part in ("", ".", "..") for part in components)
        or ":" in components[0]
    ):
        raise ValueError(f"Unsafe archive path: {value!r}")
    return path


def request_bytes(url: str) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    parsed_url = urllib.parse.urlsplit(url)
    github_token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if parsed_url.scheme == "https" and parsed_url.hostname == "api.github.com" and github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    request = urllib.request.Request(url, headers=headers)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                return response.read()
        except (http.client.IncompleteRead, TimeoutError, urllib.error.URLError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("unreachable download retry state")


def download_release_asset(asset: dict, cache_directory: Path) -> Path:
    """Stream a pinned GitHub release asset to disk and verify its advertised digest."""
    cache_directory.mkdir(parents=True, exist_ok=True)
    asset_name = asset["name"]
    asset_url = asset["browser_download_url"]
    digest_spec = asset.get("digest")
    digest_algorithm, expected_digest = (
        digest_spec.split(":", 1) if isinstance(digest_spec, str) and ":" in digest_spec
        else ("", "")
    )
    cache_key = hashlib.sha256(asset_url.encode()).hexdigest()[:16]
    cached_path = cache_directory / f"{cache_key}-{Path(asset_name).name}"

    def matches_cache(path: Path) -> bool:
        if not path.is_file() or path.stat().st_size != asset.get("size"):
            return False
        if not expected_digest:
            return True
        hasher = hashlib.new(digest_algorithm)
        with path.open("rb") as cached:
            for chunk in iter(lambda: cached.read(1024 * 1024), b""):
                hasher.update(chunk)
        return hasher.hexdigest().lower() == expected_digest.lower()

    if matches_cache(cached_path):
        return cached_path
    cached_path.unlink(missing_ok=True)
    temporary_path = cached_path.with_suffix(cached_path.suffix + ".partial")
    temporary_path.unlink(missing_ok=True)
    request = urllib.request.Request(asset_url, headers={"User-Agent": USER_AGENT})
    for attempt in range(4):
        hasher = hashlib.new(digest_algorithm or "sha256")
        try:
            with urllib.request.urlopen(request, timeout=180) as response, temporary_path.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    hasher.update(chunk)
            if temporary_path.stat().st_size != asset.get("size"):
                raise RuntimeError(
                    f"Downloaded size mismatch for {asset_name}: "
                    f"{temporary_path.stat().st_size} != {asset.get('size')}"
                )
            actual_digest = hasher.hexdigest().lower()
            if expected_digest and actual_digest != expected_digest.lower():
                raise RuntimeError(
                    f"SHA digest mismatch for {asset_name}: "
                    f"expected {expected_digest}, got {actual_digest}"
                )
            temporary_path.replace(cached_path)
            return cached_path
        except (http.client.IncompleteRead, TimeoutError, urllib.error.URLError):
            temporary_path.unlink(missing_ok=True)
            if attempt == 3:
                raise
            time.sleep(2**attempt)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise
    raise RuntimeError("unreachable release asset download retry state")


def upstream_release(repository: str, version: str | None) -> dict:
    endpoint = (
        f"releases/tags/{urllib.parse.quote(version, safe='')}"
        if version
        else "releases/latest"
    )
    data = json.loads(request_bytes(f"https://api.github.com/repos/{repository}/{endpoint}"))
    if not data.get("tag_name"):
        raise RuntimeError(f"Upstream release has no tag: {repository}")
    return data


def release_license_files(pack_id: str, repository: str, tag: str) -> dict[str, bytes]:
    names = LICENSE_NAMES.get(pack_id, ("LICENSE",))
    return {
        name: request_bytes(
            f"https://raw.githubusercontent.com/{repository}/{tag}/{name}"
        )
        for name in names
    }


def upstream_binary(pack_id: str, asset_name: str, payload: bytes) -> bytes:
    if asset_name.endswith(".gz"):
        if asset_name.endswith(".tar.gz"):
            with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
                candidates = []
                expected = {
                    "cmake": "neocmakelsp",
                    "makefile": "make-ls",
                    "markdown": "markdown-oxide",
                    "php": "php-lsp",
                }[pack_id]
                for info in archive.getmembers():
                    safe_relative_path(info.name.rstrip("/"))
                    if info.isfile() and Path(info.name).name in {
                        expected,
                        expected + ".exe",
                    }:
                        candidates.append(info)
                if len(candidates) != 1:
                    raise RuntimeError(
                        f"Expected one {expected} executable in {asset_name}, "
                        f"found {len(candidates)}"
                    )
                extracted = archive.extractfile(candidates[0])
                if extracted is None:
                    raise RuntimeError(f"Could not read {expected} from {asset_name}")
                return extracted.read()
        return gzip.decompress(payload)
    if asset_name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            candidates = []
            for info in archive.infolist():
                safe_relative_path(info.filename.rstrip("/"))
                expected = {
                    "rust": {"rust-analyzer.exe"},
                    "cmake": {"neocmakelsp.exe", "neocmakelsp"},
                    "makefile": {"make-ls.exe", "make-ls"},
                    "markdown": {"markdown-oxide.exe", "markdown-oxide"},
                    "php": {"php-lsp.exe", "php-lsp"},
                }.get(pack_id, set())
                if not info.is_dir() and Path(info.filename).name.lower() in expected:
                    candidates.append(info)
            if len(candidates) != 1:
                raise RuntimeError(
                    f"Expected one {pack_id} executable in {asset_name}, "
                    f"found {len(candidates)}"
                )
            return archive.read(candidates[0])
    return payload


def binary_architectures(binary: bytes) -> tuple[str, set[str]]:
    """Return the executable format and CPU architectures in a native binary."""
    if binary.startswith(b"\x7fELF"):
        if len(binary) < 20:
            raise ValueError("Truncated ELF executable")
        endian = "<" if binary[5] == 1 else ">" if binary[5] == 2 else None
        if endian is None:
            raise ValueError("Unsupported ELF byte order")
        machine = struct.unpack_from(endian + "H", binary, 18)[0]
        arch = {62: "x64", 183: "arm64"}.get(machine)
        if arch is None:
            raise ValueError(f"Unsupported ELF machine id: {machine}")
        return "elf", {arch}

    if binary.startswith(b"MZ"):
        if len(binary) < 64:
            raise ValueError("Truncated PE executable")
        pe_offset = struct.unpack_from("<I", binary, 0x3C)[0]
        if len(binary) < pe_offset + 6 or binary[pe_offset : pe_offset + 4] != b"PE\0\0":
            raise ValueError("Invalid PE executable header")
        machine = struct.unpack_from("<H", binary, pe_offset + 4)[0]
        arch = {0x8664: "x64", 0xAA64: "arm64"}.get(machine)
        if arch is None:
            raise ValueError(f"Unsupported PE machine id: {machine:#x}")
        return "pe", {arch}

    magic = binary[:4]
    thin_mach_o = {
        b"\xcf\xfa\xed\xfe": ("<", "x64"),
        b"\xfe\xed\xfa\xcf": (">", "x64"),
    }
    if magic in thin_mach_o:
        endian, _ = thin_mach_o[magic]
        if len(binary) < 8:
            raise ValueError("Truncated Mach-O executable")
        cpu_type = struct.unpack_from(endian + "I", binary, 4)[0]
        arch = {0x01000007: "x64", 0x0100000C: "arm64"}.get(cpu_type)
        if arch is None:
            raise ValueError(f"Unsupported Mach-O CPU type: {cpu_type:#x}")
        return "macho", {arch}

    fat_formats = {
        b"\xca\xfe\xba\xbe": (">", 20),
        b"\xbe\xba\xfe\xca": ("<", 20),
        b"\xca\xfe\xba\xbf": (">", 32),
        b"\xbf\xba\xfe\xca": ("<", 32),
    }
    if magic in fat_formats:
        endian, entry_size = fat_formats[magic]
        if len(binary) < 8:
            raise ValueError("Truncated universal Mach-O executable")
        count = struct.unpack_from(endian + "I", binary, 4)[0]
        if count > 32 or len(binary) < 8 + count * entry_size:
            raise ValueError("Invalid universal Mach-O architecture table")
        architectures = set()
        for index in range(count):
            cpu_type = struct.unpack_from(endian + "I", binary, 8 + index * entry_size)[0]
            arch = {0x01000007: "x64", 0x0100000C: "arm64"}.get(cpu_type)
            if arch is not None:
                architectures.add(arch)
        if not architectures:
            raise ValueError("Universal Mach-O contains no supported CPU architectures")
        return "macho", architectures

    raise ValueError("Unrecognized native executable format")


def validate_binary_target(binary: bytes, target: str) -> None:
    file_format, architectures = binary_architectures(binary)
    operating_system, expected_arch = target.split("-", 1)
    expected_format = {"linux": "elf", "macos": "macho", "windows": "pe"}[operating_system]
    if file_format != expected_format:
        raise ValueError(
            f"{target} requires {expected_format}, upstream binary is {file_format}"
        )
    if expected_arch not in architectures:
        raise ValueError(
            f"{target} requires {expected_arch}, upstream binary contains "
            f"{', '.join(sorted(architectures))}"
        )


def collect_npm_licenses(node_modules: Path, license_root: Path) -> int:
    package_records = []
    seen_packages = set()
    candidates = {"license", "license.md", "license.txt", "licence", "copying", "notice", "notice.txt"}
    for package_json in sorted(node_modules.rglob("package.json")):
        if not package_json.is_file():
            continue
        relative_parts = package_json.parent.relative_to(node_modules).parts
        nested_modules_index = max(
            (index for index, part in enumerate(relative_parts) if part == "node_modules"),
            default=-1,
        )
        package_parts = relative_parts[nested_modules_index + 1:]
        is_package_root = len(package_parts) == 1 or (
            len(package_parts) == 2 and package_parts[0].startswith("@")
        )
        if not is_package_root:
            continue
        metadata = json.loads(package_json.read_text())
        name = metadata.get("name")
        version = metadata.get("version")
        license_value = metadata.get("license")
        files = [
            child
            for child in package_json.parent.iterdir()
            if child.is_file() and child.name.lower() in candidates
        ]
        if not isinstance(name, str) or not isinstance(version, str):
            raise RuntimeError(f"Invalid npm package metadata: {package_json}")
        key = (name, version)
        if key in seen_packages:
            continue
        seen_packages.add(key)
        if isinstance(license_value, dict):
            license_value = license_value.get("type")
        if not isinstance(license_value, str) or not license_value.strip():
            legacy_licenses = metadata.get("licenses")
            if isinstance(legacy_licenses, list):
                legacy_types = [
                    item.get("type") if isinstance(item, dict) else item
                    for item in legacy_licenses
                ]
                legacy_types = [
                    item.strip()
                    for item in legacy_types
                    if isinstance(item, str) and item.strip()
                ]
                if legacy_types:
                    license_value = " OR ".join(dict.fromkeys(legacy_types))
        if not isinstance(license_value, str) or not license_value.strip():
            license_files = [
                path for path in files
                if path.name.lower().startswith(("license", "licence", "copying"))
            ]
            headers = [
                path.read_text(errors="replace").splitlines()[:5]
                for path in license_files
            ]
            if headers and all(
                "mit license" in " ".join(lines).lower() for lines in headers
            ):
                license_value = "MIT"
        if not isinstance(license_value, str) or not license_value.strip():
            raise RuntimeError(f"npm dependency has no license metadata: {name}@{version}")
        license_directory = license_root / "npm" / f"{name.replace('/', '+')}@{version}"
        if files:
            license_directory.mkdir(parents=True, exist_ok=True)
            for license_file in files:
                shutil.copyfile(license_file, license_directory / license_file.name)
        package_records.append(
            {"name": name, "version": version, "license": license_value}
        )

    if not package_records:
        raise RuntimeError("npm install produced no production dependencies")
    license_root.mkdir(parents=True, exist_ok=True)
    (license_root / "npm-dependencies.json").write_text(
        json.dumps(package_records, indent=2) + "\n"
    )
    return len(package_records)


def unpack_node_runtime(payload: bytes, target: str) -> tuple[bytes, bytes]:
    archive_path = "node.exe" if target.startswith("windows-") else "bin/node"
    executable = None
    license_text = None
    if target.startswith("windows-"):
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            for member in archive.infolist():
                if member.is_dir():
                    continue
                safe_relative_path(member.filename)
                basename = Path(member.filename).name.lower()
                if basename == "node.exe":
                    if executable is not None:
                        raise RuntimeError("Node.js archive contains duplicate node.exe files")
                    executable = archive.read(member)
                elif basename == "license":
                    license_text = archive.read(member)
    else:
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:xz") as archive:
            for member in archive.getmembers():
                safe_relative_path(member.name.rstrip("/"))
                if not member.isfile():
                    continue
                basename = Path(member.name).name.lower()
                if member.name.endswith(archive_path):
                    if executable is not None:
                        raise RuntimeError("Node.js archive contains duplicate node binaries")
                    source = archive.extractfile(member)
                    if source is not None:
                        executable = source.read()
                elif basename == "license":
                    source = archive.extractfile(member)
                    if source is not None:
                        license_text = source.read()
    if executable is None or license_text is None:
        raise RuntimeError("Node.js archive is missing its executable or license")
    validate_binary_target(executable, target)
    return executable, license_text


def node_asset_name(target: str) -> str:
    platform, _ = NODE_RUNTIME_ASSETS[target]
    suffix = ".zip" if target.startswith("windows-") else ".tar.xz"
    return f"node-{NODE_RUNTIME_VERSION}-{platform}{suffix}"


def go_target_environment(target: str) -> dict[str, str]:
    operating_system, architecture = target.split("-", 1)
    go_os = {"linux": "linux", "macos": "darwin", "windows": "windows"}[
        operating_system
    ]
    go_arch = {"x64": "amd64", "arm64": "arm64"}[architecture]
    return {"GOOS": go_os, "GOARCH": go_arch, "CGO_ENABLED": "0"}


def cached_go_licenses(out_dir: Path) -> Path:
    tool_directory = out_dir.resolve() / ".cache" / f"go-licenses-{GO_LICENSES_VERSION}"
    executable = tool_directory / ("go-licenses.exe" if os.name == "nt" else "go-licenses")
    if executable.is_file():
        return executable
    tool_directory.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["GOBIN"] = str(tool_directory)
    subprocess.run(
        ["go", "install", f"github.com/google/go-licenses/v2@{GO_LICENSES_VERSION}"],
        check=True,
        env=environment,
    )
    if not executable.is_file():
        raise RuntimeError("go-licenses install completed without its executable")
    return executable


def build_go_pack(pack_id: str, target: str, out_dir: Path, pack: dict) -> dict:
    module_specification = GO_MODULES[pack_id]
    module_path, module_version = module_specification.rsplit("@", 1)
    is_windows = target.startswith("windows-")
    executable_name = pack["command"] + (".exe" if is_windows else "")

    with tempfile.TemporaryDirectory(prefix=f"forge-lsp-{pack_id}-") as temp:
        temp_root = Path(temp)
        staging = temp_root / "payload"
        staging.mkdir()
        binary_directory = staging / "bin"
        binary_directory.mkdir()
        environment = os.environ.copy()
        environment.update(go_target_environment(target))
        environment["GOBIN"] = str(binary_directory)
        subprocess.run(["go", "install", module_specification], check=True, env=environment)
        executable = binary_directory / executable_name
        if not executable.is_file():
            raise RuntimeError(f"Go install produced no executable: {executable_name}")
        binary = executable.read_bytes()
        validate_binary_target(binary, target)
        executable.chmod(0o644 if is_windows else 0o755)

        license_tool = cached_go_licenses(out_dir)
        license_workspace = temp_root / "license-workspace"
        license_workspace.mkdir()
        (license_workspace / "go.mod").write_text(
            "module forge-language-server-pack\n\n"
            "go 1.27.0\n"
        )
        subprocess.run(
            ["go", "get", f"{module_path}@{module_version}"],
            cwd=license_workspace,
            check=True,
            env=environment,
        )
        license_directory = staging / "licenses"
        license_directory.mkdir()
        ignored_modules = [
            module_path
            for module_path in GO_LICENSE_OVERRIDES
            if module_path in subprocess.run(
                ["go", "list", "-m", "all"],
                cwd=license_workspace,
                check=True,
                capture_output=True,
                text=True,
                env=environment,
            ).stdout.split()
        ]
        ignore_args = [item for module in ignored_modules for item in ("--ignore", module)]
        report = subprocess.run(
            [str(license_tool), "report", module_path, *ignore_args],
            cwd=license_workspace,
            check=True,
            capture_output=True,
            text=True,
            env=environment,
        )
        (license_directory / "go-dependencies.csv").write_text(report.stdout)
        subprocess.run(
            [
                str(license_tool),
                "save",
                module_path,
                *ignore_args,
                f"--save_path={license_directory / 'third-party'}",
            ],
            cwd=license_workspace,
            check=True,
            env=environment,
        )
        license_overrides = []
        for overridden_module in ignored_modules:
            metadata = json.loads(
                subprocess.run(
                    ["go", "list", "-m", "-json", overridden_module],
                    cwd=license_workspace,
                    check=True,
                    capture_output=True,
                    text=True,
                    env=environment,
                ).stdout
            )
            module_directory = Path(metadata["Dir"])
            candidates = [
                path
                for path in module_directory.iterdir()
                if path.is_file()
                and path.name.lower().startswith(("license", "licence", "copying", "notice"))
            ]
            if not candidates:
                raise RuntimeError(
                    f"No license file found for overridden Go module {overridden_module}"
                )
            destination = (
                license_directory
                / "overrides"
                / f"{overridden_module.replace('/', '+')}@{metadata['Version']}"
            )
            destination.mkdir(parents=True, exist_ok=True)
            for source in candidates:
                shutil.copyfile(source, destination / source.name)
            license_overrides.append(
                {
                    "module": overridden_module,
                    "version": metadata["Version"],
                    "license": GO_LICENSE_OVERRIDES[overridden_module],
                    "files": [source.name for source in candidates],
                }
            )
        (license_directory / "go-license-overrides.json").write_text(
            json.dumps(license_overrides, indent=2) + "\n"
        )
        if not any(path.is_file() for path in license_directory.rglob("*")):
            raise RuntimeError(f"No license notices were collected for {module_path}")

        output_path = out_dir / (
            f"forge-lsp-{pack_id}-{target}."
            f"{'zip' if is_windows else 'tar.gz'}"
        )
        archive_payload(staging, output_path, "zip" if is_windows else "tar.gz")

    return {
        "id": pack_id,
        "target": target,
        "serverVersion": module_version,
        "archive": output_path.name,
        "entrypoint": f"bin/{executable_name}",
    }


def cached_csharp_source(out_dir: Path) -> Path:
    source_directory = out_dir.resolve() / ".cache" / "csharp-source"
    source_directory.mkdir(parents=True, exist_ok=True)
    archive_path = source_directory / f"{CSHARP_COMMIT}.tar.gz"
    if not archive_path.is_file():
        url = f"https://codeload.github.com/{CSHARP_REPOSITORY}/tar.gz/{CSHARP_COMMIT}"
        temporary_path = archive_path.with_suffix(".tar.gz.partial")
        temporary_path.write_bytes(request_bytes(url))
        temporary_path.replace(archive_path)
    return archive_path


def extract_csharp_source(archive_path: Path, destination: Path) -> Path:
    destination.mkdir(parents=True)
    symlinks = []
    extracted_files = set()
    with tarfile.open(archive_path, mode="r:gz") as archive:
        root_directory = None
        for member in archive.getmembers():
            relative = safe_relative_path(member.name.rstrip("/"))
            if root_directory is None:
                root_directory = relative.parts[0]
            if relative.parts[0] != root_directory:
                raise RuntimeError("C# source archive contains multiple root directories")
            if member.isdir():
                continue
            relative_path = PurePosixPath(*relative.parts[1:])
            if not relative_path.parts:
                raise RuntimeError("C# source archive contains an empty file path")
            relative_name = relative_path.as_posix()
            output_path = destination.joinpath(*relative_path.parts)
            if member.issym():
                target = PurePosixPath(member.linkname)
                if target.is_absolute():
                    raise RuntimeError(f"C# source archive has an absolute symlink: {member.name}")
                normalized = list(relative_path.parts[:-1])
                for part in target.parts:
                    if part in {"", "."}:
                        continue
                    if part == "..":
                        if not normalized:
                            raise RuntimeError(
                                f"C# source symlink escapes its root: {member.name}"
                            )
                        normalized.pop()
                    else:
                        normalized.append(part)
                symlinks.append((relative_name, PurePosixPath(*normalized)))
                continue
            if not member.isfile():
                raise RuntimeError(f"Unsupported C# source archive entry: {member.name}")
            if relative_name in extracted_files:
                raise RuntimeError(f"C# source archive contains duplicate file: {member.name}")
            source = archive.extractfile(member)
            if source is None:
                raise RuntimeError(f"Could not read C# source entry: {member.name}")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(source.read())
            extracted_files.add(relative_name)
    for relative_name, target_relative in symlinks:
        output_path = destination.joinpath(*PurePosixPath(relative_name).parts)
        target_path = destination.joinpath(*target_relative.parts)
        if not target_path.is_file():
            raise RuntimeError(
                f"C# source symlink target is missing: {relative_name} -> {target_relative}"
            )
        target_contents = target_path.read_bytes()
        if output_path.exists():
            if output_path.read_bytes() != target_contents:
                raise RuntimeError(f"C# source symlink conflicts with a file: {relative_name}")
            continue
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(target_contents)
    if root_directory is None:
        raise RuntimeError("C# source archive is empty")
    if not (destination / "LICENSE").is_file():
        raise RuntimeError("C# source archive is missing its MIT license")
    return destination


class NuGetLicenseTextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_heading = False
        self.heading = []
        self.capturing = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "h2":
            self.in_heading = True
            self.heading = []
        if self.capturing and tag in {"p", "br", "pre"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "h2" and self.in_heading:
            heading = " ".join("".join(self.heading).split()).lower()
            self.capturing = heading == "license text"
            self.in_heading = False
        elif self.capturing and tag in {"p", "pre"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_heading:
            self.heading.append(data)
        elif self.capturing:
            self.parts.append(data)

    def text(self) -> str:
        return "\n".join(
            line.strip()
            for line in "".join(self.parts).splitlines()
            if line.strip()
        )


def nuget_spdx_license_text(expression: str, copyright: str, authors: str) -> str:
    license_url = "https://licenses.nuget.org/" + urllib.parse.quote(expression, safe="-.")
    page = request_bytes(license_url).decode("utf-8", errors="replace")
    parser = NuGetLicenseTextParser()
    parser.feed(page)
    license_text = parser.text()
    if len(license_text) < 250:
        raise RuntimeError(f"NuGet returned no complete text for license {expression}")
    attribution = copyright.strip()
    if attribution and not any(
        marker in attribution.lower() for marker in ("copyright", "©", "(c)")
    ):
        holder = "" if authors.lower() in attribution.lower() else f" {authors}"
        attribution = f"Copyright (c) {attribution}{holder}".strip()
    elif not attribution:
        attribution = f"Copyright (c) {authors}".strip()
    license_text = re.sub(
        r"<year>\s*(?:&lt;)?<copyright holders>(?:&gt;)?",
        attribution,
        license_text,
    )
    license_text = re.sub(
        r"THE AUTHORS OR COPYRIGHT HOLDERS", authors or copyright or "the package authors",
        license_text,
        flags=re.IGNORECASE,
    )
    if "<copyright holders>" in license_text or "<year>" in license_text:
        raise RuntimeError(
            f"NuGet license {expression} has an unresolved copyright placeholder"
        )
    return license_text.rstrip() + "\n"


def collect_dotnet_licenses(
    source_root: Path,
    publish_root: Path,
    nuget_packages: Path,
    license_root: Path,
) -> int:
    license_root.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_root / "LICENSE", license_root / "LICENSE-csharp-ls-MIT")
    for notice in publish_root.iterdir():
        if notice.is_file() and notice.name.lower() in {
            "license.txt", "thirdpartynotices.txt", "third-party-notices.txt"
        }:
            shutil.copyfile(notice, license_root / f"dotnet-{notice.name}")

    assets_path = source_root / "src" / "CSharpLanguageServer" / "obj" / "project.assets.json"
    if not assets_path.is_file():
        raise RuntimeError("dotnet restore did not produce project.assets.json")
    dependency_manifest = json.loads(assets_path.read_text())
    runtime_package_keys = set()
    for target in dependency_manifest.get("targets", {}).values():
        for package_key, package_assets in target.items():
            if any(package_assets.get(asset_kind) for asset_kind in ("runtime", "runtimeTargets")):
                runtime_package_keys.add(package_key)
    records = []
    for package_key, package_metadata in sorted(
        dependency_manifest.get("libraries", {}).items()
    ):
        if package_metadata.get("type") != "package" or package_key not in runtime_package_keys:
            continue
        package_name, package_version = package_key.rsplit("/", 1)
        package_directory = nuget_packages / package_name.lower() / package_version.lower()
        if not package_directory.is_dir():
            raise RuntimeError(f"Restored NuGet package directory is missing: {package_key}")
        nuspecs = sorted(package_directory.glob("*.nuspec"))
        license_expression = ""
        license_url = ""
        package_authors = ""
        package_copyright = ""
        repository_url = ""
        specified_license_file = ""
        if nuspecs:
            root = ET.parse(nuspecs[0]).getroot()
            metadata = next(
                (element for element in root if element.tag.rsplit("}", 1)[-1] == "metadata"),
                root,
            )
            for element in metadata:
                if element.tag.rsplit("}", 1)[-1] == "license":
                    license_expression = (element.text or "").strip()
                    if element.attrib.get("type") == "file":
                        specified_license_file = license_expression
                elif element.tag.rsplit("}", 1)[-1] == "licenseUrl":
                    license_url = (element.text or "").strip()
                elif element.tag.rsplit("}", 1)[-1] == "authors":
                    package_authors = (element.text or "").strip()
                elif element.tag.rsplit("}", 1)[-1] == "copyright":
                    package_copyright = (element.text or "").strip()
                elif element.tag.rsplit("}", 1)[-1] == "repository":
                    repository_url = element.attrib.get("url", "").strip()
        candidates = {
            "license", "license.txt", "license.md", "license.html", "licence",
            "licence.txt", "copying", "copying.txt", "notice", "notice.txt",
            "thirdpartynotices.txt", "third-party-notices.txt",
        }
        license_files = [
            path for path in package_directory.rglob("*")
            if path.is_file() and path.name.lower() in candidates
        ]
        if specified_license_file:
            declared_file = package_directory / specified_license_file
            if declared_file.is_file() and declared_file not in license_files:
                license_files.append(declared_file)
        destination = license_root / "nuget" / f"{package_name}@{package_version}"
        bundled_files = []
        if license_files:
            destination.mkdir(parents=True, exist_ok=True)
            for license_file in license_files:
                relative_file = license_file.relative_to(package_directory)
                output_file = destination / relative_file
                output_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(license_file, output_file)
                bundled_files.append(relative_file.as_posix())
        elif package_key.lower() in DOTNET_LICENSE_URL_OVERRIDES:
            license_url = DOTNET_LICENSE_URL_OVERRIDES[package_key.lower()]
            license_text = request_bytes(license_url)
            if len(license_text) < 500:
                raise RuntimeError(f"License source is unexpectedly short for {package_key}")
            destination.mkdir(parents=True, exist_ok=True)
            license_name = f"LICENSE-{package_name}.txt"
            (destination / license_name).write_bytes(license_text)
            bundled_files.append(license_name)
        elif license_expression:
            license_text = nuget_spdx_license_text(
                license_expression, package_copyright, package_authors or package_name
            )
            destination.mkdir(parents=True, exist_ok=True)
            license_name = f"LICENSE-{package_name}.txt"
            (destination / license_name).write_text(license_text)
            bundled_files.append(license_name)
        elif license_url:
            license_text = request_bytes(license_url)
            if len(license_text) < 500:
                raise RuntimeError(f"License URL is not a complete notice for {package_key}")
            destination.mkdir(parents=True, exist_ok=True)
            license_name = f"LICENSE-{package_name}.txt"
            (destination / license_name).write_bytes(license_text)
            bundled_files.append(license_name)
        else:
            raise RuntimeError(
                f"NuGet runtime dependency has no license or license URL: {package_key}"
            )
        if nuspecs:
            nuspec_copy = destination / "package.nuspec"
            if not nuspec_copy.exists():
                shutil.copyfile(nuspecs[0], nuspec_copy)
                bundled_files.append("package.nuspec")
        records.append(
            {
                "name": package_name,
                "version": package_version,
                "license": license_expression or license_url,
                "authors": package_authors,
                "copyright": package_copyright,
                "repository": repository_url,
                "files": bundled_files,
            }
        )
    if not records:
        raise RuntimeError("dotnet restore produced no third-party package records")
    (license_root / "nuget-dependencies.json").write_text(
        json.dumps(records, indent=2) + "\n"
    )
    return len(records)


def current_native_target() -> str:
    machine = platform.machine().lower()
    architecture = {
        "x86_64": "x64",
        "amd64": "x64",
        "aarch64": "arm64",
        "arm64": "arm64",
    }.get(machine)
    operating_system = {
        "linux": "linux",
        "darwin": "macos",
        "windows": "windows",
    }.get(platform.system().lower())
    if architecture is None or operating_system is None:
        raise RuntimeError(
            f"Unsupported host for Java runtime build: {platform.system()} {platform.machine()}"
        )
    return f"{operating_system}-{architecture}"


def source_build_environment(pack_id: str, target: str) -> dict[str, str]:
    environment = os.environ.copy()
    if pack_id == "markdown" and target == "windows-arm64":
        existing_flags = environment.get("RUSTFLAGS", "").strip()
        environment["RUSTFLAGS"] = f"{existing_flags} --cap-lints=warn".strip()
    return environment


def extract_jdk_archive(archive_path: Path, destination: Path, target: str) -> Path:
    destination.mkdir(parents=True)
    if target.startswith("windows-"):
        with zipfile.ZipFile(archive_path) as archive:
            seen = set()
            for member in archive.infolist():
                relative = safe_relative_path(member.filename.rstrip("/"))
                if relative.as_posix() in seen:
                    raise RuntimeError(f"JDK archive contains a duplicate path: {member.filename}")
                seen.add(relative.as_posix())
                if member.is_dir():
                    destination.joinpath(*relative.parts).mkdir(parents=True, exist_ok=True)
                    continue
                mode = member.external_attr >> 16
                if mode & 0o170000 == 0o120000:
                    raise RuntimeError(f"JDK zip contains a symbolic link: {member.filename}")
                output = destination.joinpath(*relative.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(archive.read(member))
                output.chmod(mode & 0o777 or 0o644)
    else:
        deferred_links = []
        seen = set()

        def relative_member_path(member: tarfile.TarInfo) -> PurePosixPath | None:
            name = member.name
            while name.startswith("./"):
                name = name[2:]
            name = name.rstrip("/")
            if member.isdir() and name in {"", "."}:
                return None
            return safe_relative_path(name)

        with tarfile.open(archive_path, mode="r:gz") as archive:
            members = archive.getmembers()
            roots = {
                relative.parts[0]
                for member in members
                if (relative := relative_member_path(member)) is not None
            }
            if len(roots) != 1:
                raise RuntimeError("JDK archive contains multiple root directories")
            root_name = next(iter(roots))
            for member in members:
                relative = relative_member_path(member)
                if relative is None:
                    continue
                relative_name = relative.as_posix()
                if relative_name in seen:
                    raise RuntimeError(f"JDK archive contains a duplicate path: {member.name}")
                seen.add(relative_name)
                output = destination.joinpath(*relative.parts)
                if member.isdir():
                    output.mkdir(parents=True, exist_ok=True)
                    continue
                if member.issym():
                    link_target = PurePosixPath(member.linkname)
                    if link_target.is_absolute():
                        raise RuntimeError(f"JDK archive has an absolute symbolic link: {member.name}")
                    normalized = list(relative.parts[:-1])
                    for component in link_target.parts:
                        if component in {"", "."}:
                            continue
                        if component == "..":
                            if len(normalized) <= 1:
                                raise RuntimeError(
                                    f"JDK symbolic link escapes {root_name}: {member.name}"
                                )
                            normalized.pop()
                        else:
                            normalized.append(component)
                    deferred_links.append((output, member.linkname, tuple(normalized)))
                    continue
                if member.islnk():
                    raise RuntimeError(f"JDK archive contains an unsupported hard link: {member.name}")
                if not member.isfile():
                    raise RuntimeError(f"Unsupported JDK archive entry: {member.name}")
                source = archive.extractfile(member)
                if source is None:
                    raise RuntimeError(f"Could not read JDK archive entry: {member.name}")
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("wb") as target_file:
                    shutil.copyfileobj(source, target_file)
                output.chmod(member.mode & 0o777 or 0o644)
        for output, linkname, target_parts in deferred_links:
            target_path = destination.joinpath(*target_parts)
            if not target_path.exists():
                raise RuntimeError(f"JDK symbolic link target is missing: {output} -> {linkname}")
            output.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(linkname, output)

    executable_name = "jlink.exe" if target.startswith("windows-") else "jlink"
    candidates = list(destination.rglob(executable_name))
    candidates = [path for path in candidates if path.parent.name == "bin"]
    if len(candidates) != 1:
        raise RuntimeError(f"JDK archive must contain one bin/{executable_name}")
    return candidates[0].parent.parent


def build_java_runtime(target: str, out_dir: Path) -> tuple[Path, Path]:
    cache_root = out_dir.resolve() / ".cache" / "java-runtime" / JAVA_RUNTIME_VERSION / target
    runtime_home = cache_root / "runtime"
    license_root = cache_root / "licenses"
    java_name = "java.exe" if target.startswith("windows-") else "java"
    java_path = runtime_home / "bin" / java_name
    runtime_metadata = {
        "version": JAVA_RUNTIME_VERSION,
        "target": target,
        "archive": JAVA_RUNTIME_ASSETS[target]["name"],
        "digest": JAVA_RUNTIME_ASSETS[target]["digest"],
        "modules": JAVA_RUNTIME_MODULES.split(","),
        "options": list(JAVA_RUNTIME_OPTIONS),
    }
    metadata_path = license_root / "runtime.json"
    if java_path.is_file() and metadata_path.is_file():
        if json.loads(metadata_path.read_text()) == runtime_metadata:
            return runtime_home, license_root

    asset = JAVA_RUNTIME_ASSETS[target]
    archive_path = download_release_asset(
        asset,
        out_dir.resolve() / ".cache" / "upstream-java" / JAVA_RUNTIME_VERSION,
    )
    with tempfile.TemporaryDirectory(prefix=f"forge-java-{target}-") as temp:
        temp_root = Path(temp)
        jdk_root = extract_jdk_archive(archive_path, temp_root / "jdk", target)
        jlink_name = "jlink.exe" if target.startswith("windows-") else "jlink"
        java_home_executable = jdk_root / "bin" / jlink_name
        if not java_home_executable.is_file():
            raise RuntimeError(f"JDK {target} is missing {jlink_name}")
        staged_runtime = temp_root / "runtime"
        subprocess.run(
            [
                str(java_home_executable),
                "--add-modules", JAVA_RUNTIME_MODULES,
                *JAVA_RUNTIME_OPTIONS,
                "--output", str(staged_runtime),
            ],
            check=True,
            cwd=jdk_root,
        )
        staged_java = staged_runtime / "bin" / java_name
        java_probe = subprocess.run(
            [str(staged_java), "-version"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if "25." not in java_probe.stdout:
            raise RuntimeError(f"Expected the bundled Java 25 runtime, got {java_probe.stdout!r}")
        staged_licenses = temp_root / "licenses"
        staged_licenses.mkdir()
        legal_directory = jdk_root / "legal"
        if legal_directory.is_dir():
            shutil.copytree(legal_directory, staged_licenses / "jdk-legal")
        root_notices = {
            "license", "license.txt", "third_party_readme", "third_party_readme.txt",
            "thirdpartynotices.txt", "notice", "notice.txt",
        }
        for file_path in jdk_root.iterdir():
            if file_path.is_file() and file_path.name.lower() in root_notices:
                shutil.copyfile(file_path, staged_licenses / file_path.name)
        if not any(path.is_file() for path in staged_licenses.rglob("*")):
            raise RuntimeError("Microsoft OpenJDK archive has no bundled license notices")
        (staged_licenses / "runtime.json").write_text(
            json.dumps(runtime_metadata, indent=2) + "\n"
        )
        cache_root.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(runtime_home, ignore_errors=True)
        shutil.rmtree(license_root, ignore_errors=True)
        shutil.copytree(staged_runtime, runtime_home, symlinks=True)
        shutil.copytree(staged_licenses, license_root)
    return runtime_home, license_root


def extract_java_distribution(archive_path: Path, destination: Path) -> Path:
    destination.mkdir(parents=True)
    seen = set()
    symlinks = []
    if tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path, mode="r:gz") as archive:
            members = archive.getmembers()
            checked = [safe_relative_path(member.name.rstrip("/")) for member in members]
            roots = {path.parts[0] for path in checked}
            strip_root = (
                len(roots) == 1
                and any(path.as_posix() == next(iter(roots)) for path in checked)
            )
            for member, relative in zip(members, checked):
                parts = relative.parts[1:] if strip_root else relative.parts
                if not parts:
                    continue
                relative_name = PurePosixPath(*parts).as_posix()
                output = destination.joinpath(*parts)
                if member.isdir():
                    output.mkdir(parents=True, exist_ok=True)
                    continue
                if member.issym():
                    link_target = PurePosixPath(member.linkname)
                    if link_target.is_absolute():
                        raise RuntimeError(f"Java distribution has an absolute symlink: {member.name}")
                    normalized = list(PurePosixPath(*parts[:-1]).parts)
                    for component in link_target.parts:
                        if component in {"", "."}:
                            continue
                        if component == "..":
                            if not normalized:
                                raise RuntimeError(f"Java distribution symlink escapes archive root: {member.name}")
                            normalized.pop()
                        else:
                            normalized.append(component)
                    symlinks.append((relative_name, PurePosixPath(*normalized)))
                    continue
                if not member.isfile():
                    raise RuntimeError(f"Unsupported Java distribution entry: {member.name}")
                if relative_name in seen:
                    raise RuntimeError(f"Java distribution has a duplicate path: {member.name}")
                seen.add(relative_name)
                source = archive.extractfile(member)
                if source is None:
                    raise RuntimeError(f"Could not read Java distribution entry: {member.name}")
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("wb") as output_file:
                    shutil.copyfileobj(source, output_file)
                output.chmod(member.mode & 0o777 or 0o644)
    else:
        with zipfile.ZipFile(archive_path) as archive:
            names = [safe_relative_path(member.filename.rstrip("/")) for member in archive.infolist()]
            roots = {path.parts[0] for path in names}
            strip_root = (
                len(roots) == 1
                and any(path.as_posix() == next(iter(roots)) for path in names)
            )
            for member, relative in zip(archive.infolist(), names):
                parts = relative.parts[1:] if strip_root else relative.parts
                if not parts:
                    continue
                relative_name = PurePosixPath(*parts).as_posix()
                output = destination.joinpath(*parts)
                if member.is_dir():
                    output.mkdir(parents=True, exist_ok=True)
                    continue
                mode = member.external_attr >> 16
                if mode & 0o170000 == 0o120000:
                    raise RuntimeError(f"Java distribution zip contains a symlink: {member.filename}")
                if relative_name in seen:
                    raise RuntimeError(f"Java distribution has a duplicate path: {member.filename}")
                seen.add(relative_name)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(archive.read(member))
                output.chmod(mode & 0o777 or 0o644)
    for relative_name, target_relative in symlinks:
        output = destination.joinpath(*PurePosixPath(relative_name).parts)
        target_path = destination.joinpath(*target_relative.parts)
        if output.as_posix() in seen:
            continue
        if not target_path.exists() or not target_path.is_file():
            raise RuntimeError(f"Java distribution symlink target is missing: {relative_name}")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(target_path.read_bytes())
        seen.add(relative_name)
    return destination


def copy_java_distribution_licenses(source_directory: Path, destination: Path) -> int:
    def is_license_file(path: PurePosixPath) -> bool:
        name = path.name.lower()
        parent_parts = {part.lower() for part in path.parts[:-1]}
        return (
            name.startswith(("license", "notice", "about", "copyright"))
            or "about_files" in parent_parts
            or "licenses" in parent_parts
        )

    copied = 0
    for path in source_directory.rglob("*"):
        if not path.is_file():
            continue
        relative = PurePosixPath(path.relative_to(source_directory).as_posix())
        if path.suffix.lower() == ".jar":
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    if member.is_dir():
                        continue
                    member_path = safe_relative_path(member.filename)
                    if not is_license_file(PurePosixPath(*member_path.parts)):
                        continue
                    output_relative = safe_relative_path(
                        f"{relative.as_posix()}/{member_path.as_posix()}"
                    )
                    output = destination.joinpath(*output_relative.parts)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(archive.read(member))
                    copied += 1
        elif is_license_file(relative):
            output_relative = safe_relative_path(relative.as_posix())
            output = destination.joinpath(*output_relative.parts)
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output)
            copied += 1
    if copied == 0:
        raise RuntimeError("Java language server distribution contains no license notices")
    return copied


def copy_lemminx_licenses(jar_path: Path, destination: Path) -> int:
    copied = 0
    with zipfile.ZipFile(jar_path) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            relative = safe_relative_path(member.filename)
            parts = tuple(part.lower() for part in relative.parts)
            basename = parts[-1]
            if not (
                basename.startswith(("license", "notice", "about", "copyright"))
                or "license" in parts
            ):
                continue
            output = destination.joinpath(*relative.parts)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(archive.read(member))
            copied += 1
    if copied == 0:
        raise RuntimeError("LemMinX uber JAR contains no license/notice files")
    return copied


def write_java_launcher(staging: Path, target: str) -> str:
    bin_directory = staging / "bin"
    bin_directory.mkdir(parents=True, exist_ok=True)
    if target.startswith("windows-"):
        entrypoint = "jdtls.cmd"
        launcher = """@echo off\r
setlocal\r
set "SCRIPT_DIR=%~dp0"\r
set "SERVER=%SCRIPT_DIR%..\\server"\r
set "LAUNCHER="\r
for %%F in ("%SERVER%\\plugins\\org.eclipse.equinox.launcher_*.jar") do set "LAUNCHER=%%~fF"\r
if not defined LAUNCHER exit /b 2\r
set "DATA_ROOT=%LOCALAPPDATA%\\Forge\\JDTLS"\r
if not defined LOCALAPPDATA set "DATA_ROOT=%TEMP%\\Forge\\JDTLS"\r
set "WORKSPACE_KEY=%CD%"\r
set "WORKSPACE_KEY=%WORKSPACE_KEY:\\=_%"\r
set "WORKSPACE_KEY=%WORKSPACE_KEY::=_%"\r
set "DATA_DIR=%DATA_ROOT%\\%WORKSPACE_KEY%"\r
if not exist "%DATA_DIR%" mkdir "%DATA_DIR%"\r
"%SCRIPT_DIR%..\\runtime\\bin\\java.exe" -Xmx1G -Djava.awt.headless=true -Declipse.application=org.eclipse.jdt.ls.core.id1 -Dosgi.bundles.defaultStartLevel=4 -Declipse.product=org.eclipse.jdt.ls.core.product --add-modules=ALL-SYSTEM --add-opens=java.base/java.util=ALL-UNNAMED --add-opens=java.base/java.lang=ALL-UNNAMED --add-opens=java.base/sun.nio.fs=ALL-UNNAMED -jar "%LAUNCHER%" -configuration "%SERVER%\\config_win" -data "%DATA_DIR%" %*\r
exit /b %errorlevel%\r
"""
    else:
        entrypoint = "jdtls"
        configuration = "config_mac" if target.startswith("macos-") else "config_linux"
        launcher = f"""#!/bin/sh
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SERVER="$SCRIPT_DIR/../server"
RUNTIME="$SCRIPT_DIR/../runtime"
LAUNCHER=$(find "$SERVER/plugins" -maxdepth 1 -type f -name 'org.eclipse.equinox.launcher_*.jar' -print | sort | head -n 1)
if [ -z "$LAUNCHER" ]; then
  echo "JDT LS launcher jar is missing" >&2
  exit 2
fi
CACHE_ROOT="${{XDG_CACHE_HOME:-${{HOME:-${{TMPDIR:-/tmp}}/.cache}}}}/Forge/JDTLS"
WORKSPACE_KEY=$(printf %s "$PWD" | cksum | cut -d ' ' -f 1)
DATA_DIR="$CACHE_ROOT/$WORKSPACE_KEY"
mkdir -p "$DATA_DIR"
exec "$RUNTIME/bin/java" -Xmx1G -Djava.awt.headless=true \\
  -Declipse.application=org.eclipse.jdt.ls.core.id1 \\
  -Dosgi.bundles.defaultStartLevel=4 \\
  -Declipse.product=org.eclipse.jdt.ls.core.product \\
  --add-modules=ALL-SYSTEM \\
  --add-opens=java.base/java.util=ALL-UNNAMED \\
  --add-opens=java.base/java.lang=ALL-UNNAMED \\
  --add-opens=java.base/sun.nio.fs=ALL-UNNAMED \\
  -jar "$LAUNCHER" -configuration "$SERVER/{configuration}" -data "$DATA_DIR" "$@"
"""
    launcher_path = bin_directory / entrypoint
    launcher_path.write_text(launcher)
    launcher_path.chmod(0o644 if target.startswith("windows-") else 0o755)
    return f"bin/{entrypoint}"


def write_lemminx_launcher(staging: Path, target: str) -> str:
    bin_directory = staging / "bin"
    bin_directory.mkdir(parents=True, exist_ok=True)
    if target.startswith("windows-"):
        entrypoint = "lemminx.cmd"
        launcher = (
            "@echo off\r\n"
            '"%~dp0..\\runtime\\bin\\java.exe" -Djava.awt.headless=true '
            '-jar "%~dp0..\\server\\lemminx.jar" %*\r\n'
            "exit /b %errorlevel%\r\n"
        )
    else:
        entrypoint = "lemminx"
        launcher = (
            "#!/bin/sh\n"
            'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
            'exec "$SCRIPT_DIR/../runtime/bin/java" -Djava.awt.headless=true '
            '-jar "$SCRIPT_DIR/../server/lemminx.jar" "$@"\n'
        )
    launcher_path = bin_directory / entrypoint
    launcher_path.write_text(launcher)
    launcher_path.chmod(0o644 if target.startswith("windows-") else 0o755)
    return f"bin/{entrypoint}"


def write_ruby_launcher(staging: Path, target: str) -> str:
    bin_directory = staging / "bin"
    bin_directory.mkdir(parents=True, exist_ok=True)
    if target.startswith("windows-"):
        entrypoint = "ruby-lsp.cmd"
        launcher = (
            "@echo off\r\n"
            "setlocal\r\n"
            "where ruby >nul 2>&1\r\n"
            "if errorlevel 1 (echo Ruby 3.4.x is required on PATH 1>&2 & exit /b 127)\r\n"
            "ruby -e \"exit(RUBY_VERSION.split('.')[0,2] == ['3','4'] ? 0 : 1)\" >nul 2>&1\r\n"
            "if errorlevel 1 (echo Ruby 3.4.x is required on PATH 1>&2 & exit /b 1)\r\n"
            "for /f \"delims=\" %%G in ('ruby -e \"require 'rubygems'; print Gem.path.join(File::PATH_SEPARATOR)\"') do set \"BASE_GEM_PATH=%%G\"\r\n"
            "set \"GEM_HOME=%~dp0..\\vendor\"\r\n"
            "set \"GEM_PATH=%GEM_HOME%;%BASE_GEM_PATH%\"\r\n"
            "if exist \"%CD%\\Gemfile\" (\r\n"
            '  ruby "%GEM_HOME%\\bin\\ruby-lsp" %*\r\n'
            ") else (\r\n"
            "  set \"BUNDLE_GEMFILE=%GEM_HOME%\\Gemfile\"\r\n"
            '  bundle exec ruby "%GEM_HOME%\\bin\\ruby-lsp" %*\r\n'
            ")\r\n"
            "exit /b %errorlevel%\r\n"
        )
    else:
        entrypoint = "ruby-lsp"
        launcher = """#!/bin/sh
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
RUBY=$(command -v ruby || true)
if [ -z "$RUBY" ]; then
  echo "Ruby 3.4.x is required on PATH" >&2
  exit 127
fi
if ! "$RUBY" -e 'exit(RUBY_VERSION.split(".")[0, 2] == ["3", "4"] ? 0 : 1)' >/dev/null 2>&1; then
  echo "Ruby 3.4.x is required on PATH" >&2
  exit 1
fi
BASE_GEM_PATH=$("$RUBY" -e 'require "rubygems"; print Gem.path.join(File::PATH_SEPARATOR)')
export GEM_HOME="$SCRIPT_DIR/../vendor"
export GEM_PATH="$GEM_HOME:$BASE_GEM_PATH"
if [ -f "$PWD/Gemfile" ]; then
  exec "$RUBY" "$GEM_HOME/bin/ruby-lsp" "$@"
fi
export BUNDLE_GEMFILE="$GEM_HOME/Gemfile"
exec bundle exec "$RUBY" "$GEM_HOME/bin/ruby-lsp" "$@"
"""
    launcher_path = bin_directory / entrypoint
    launcher_path.write_text(launcher)
    launcher_path.chmod(0o644 if target.startswith("windows-") else 0o755)
    return f"bin/{entrypoint}"


def copy_ruby_gem_licenses(gem_home: Path, destination: Path) -> int:
    gem_root = gem_home / "gems"
    gem_directories = sorted(path for path in gem_root.iterdir() if path.is_dir()) if gem_root.is_dir() else []
    if not gem_directories:
        raise RuntimeError("Ruby LSP installation contains no unpacked gems")

    copied = 0
    for gem_directory in gem_directories:
        candidates = []
        for path in gem_directory.rglob("*"):
            if not path.is_file():
                continue
            filename = path.name.lower()
            parents = {part.lower() for part in path.relative_to(gem_directory).parts[:-1]}
            if (
                filename.startswith(("license", "licence", "copying", "notice", "copyright"))
                or filename in {"bsdl", "unlicense"}
                or "licenses" in parents
            ):
                candidates.append(path)
        if not candidates:
            raise RuntimeError(f"Ruby gem {gem_directory.name} has no license text")
        for path in candidates:
            relative = safe_relative_path(path.relative_to(gem_directory).as_posix())
            output = destination / gem_directory.name
            output = output.joinpath(*relative.parts)
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output)
            copied += 1
    return copied


def write_ruby_bundle_manifest(gem_home: Path) -> Path:
    gem_home.mkdir(parents=True, exist_ok=True)
    gemfile = gem_home / "Gemfile"
    gemfile.write_text(
        'source "https://rubygems.org"\n'
        + "".join(
            f'gem "{name}", "= {version}"\n'
            for name, version in sorted(RUBY_GEM_VERSIONS.items())
        )
    )
    return gemfile


def ruby_gem_versions_command(ruby_command: str, gem_home: Path | str) -> list[str]:
    normalized_gem_home = str(gem_home).replace("\\", "/")
    return [
        ruby_command,
        "-rjson",
        "-rrubygems",
        "-e",
        "puts JSON.generate(Dir[File.join(ARGV[0], 'specifications', '*.gemspec')].map { |f| s = Gem::Specification.load(f); [s.name, s.version.to_s] }.sort.to_h)",
        normalized_gem_home,
    ]


def build_ruby_pack(target: str, out_dir: Path, pack: dict) -> dict:
    if pack.get("upstreamVersion") != RUBY_PACKS["ruby"]:
        raise RuntimeError(
            f"Ruby pack is pinned to {RUBY_PACKS['ruby']}, "
            f"got {pack.get('upstreamVersion')}"
        )
    host_target = current_native_target()
    if target != host_target:
        raise RuntimeError(
            f"Ruby pack {target} must be built on its native host, current host is {host_target}"
        )
    ruby_command = shutil.which("ruby")
    gem_command = shutil.which("gem")
    bundle_command = shutil.which("bundle")
    if not ruby_command or not gem_command or not bundle_command:
        raise RuntimeError(
            "Building the Ruby LSP pack requires Ruby, RubyGems, and Bundler on PATH"
        )
    version_result = subprocess.run(
        [ruby_command, "-e", "print RUBY_VERSION"],
        check=True,
        capture_output=True,
        text=True,
    )
    ruby_version = version_result.stdout.strip()
    if ruby_version.split(".")[:2] != ["3", "4"]:
        raise RuntimeError(
            f"Ruby LSP native gems are built for Ruby 3.4 ABI; found Ruby {ruby_version}"
        )

    with tempfile.TemporaryDirectory(prefix="forge-lsp-ruby-") as temp:
        temp_root = Path(temp)
        staging = temp_root / "payload"
        vendor = staging / "vendor"
        (vendor / "gems").mkdir(parents=True)
        install_environment = os.environ.copy()
        install_environment["GEM_HOME"] = str(vendor)
        base_gem_path = subprocess.run(
            [ruby_command, "-rrubygems", "-e", "print Gem.path.join(File::PATH_SEPARATOR)"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        install_environment["GEM_PATH"] = os.pathsep.join(
            part for part in (str(vendor), base_gem_path) if part
        )
        for gem_name, gem_version in RUBY_GEM_VERSIONS.items():
            subprocess.run(
                [
                    gem_command,
                    "install",
                    gem_name,
                    "--version",
                    gem_version,
                    "--install-dir",
                    str(vendor),
                    "--bindir",
                    str(vendor / "bin"),
                    "--no-document",
                    "--ignore-dependencies",
                ],
                check=True,
                env=install_environment,
            )
        installed_versions = subprocess.run(
            ruby_gem_versions_command(ruby_command, vendor),
            check=True,
            capture_output=True,
            text=True,
            env=install_environment,
        )
        actual_versions = json.loads(installed_versions.stdout)
        if actual_versions != RUBY_GEM_VERSIONS:
            raise RuntimeError(
                f"Ruby LSP gem set mismatch: expected {RUBY_GEM_VERSIONS}, got {actual_versions}"
            )
        gemfile = write_ruby_bundle_manifest(vendor)
        subprocess.run(
            [bundle_command, "lock", "--local", "--gemfile", str(gemfile)],
            check=True,
            env=install_environment,
        )
        subprocess.run(
            [bundle_command, "check"],
            check=True,
            env={**install_environment, "BUNDLE_GEMFILE": str(gemfile)},
        )
        license_count = copy_ruby_gem_licenses(vendor, staging / "licenses")
        (staging / "licenses" / "ruby-gems.txt").write_text(
            "Ruby LSP runtime gem versions\n"
            + "".join(f"{name} {version}\n" for name, version in sorted(actual_versions.items()))
        )
        entrypoint = write_ruby_launcher(staging, target)
        archive_format = "zip" if target.startswith("windows-") else "tar.gz"
        archive_name = f"forge-lsp-ruby-{target}.{archive_format}"
        archive_payload(staging, out_dir / archive_name, archive_format)
        print(
            f"  included Ruby LSP {RUBY_PACKS['ruby']} with {len(actual_versions)} pinned gems "
            f"and {license_count} license files (Ruby {ruby_version})",
            flush=True,
        )
    return {
        "id": "ruby",
        "target": target,
        "serverVersion": RUBY_PACKS["ruby"],
        "archive": archive_name,
        "entrypoint": entrypoint,
    }


def build_java_pack(pack_id: str, target: str, out_dir: Path, pack: dict) -> dict:
    if pack_id not in JAVA_PACKS:
        raise ValueError(f"Unsupported Java server pack: {pack_id}")
    if pack.get("upstreamVersion") != JAVA_PACKS[pack_id]:
        raise RuntimeError(
            f"{pack_id} pack is pinned to {JAVA_PACKS[pack_id]}, "
            f"got {pack.get('upstreamVersion')}"
        )
    host_target = current_native_target()
    if target != host_target:
        raise RuntimeError(
            f"Java pack {target} must be built on its native host, current host is {host_target}"
        )
    with tempfile.TemporaryDirectory(prefix=f"forge-lsp-{pack_id}-") as temp:
        temp_root = Path(temp)
        staging = temp_root / "payload"
        server_root = staging / "server"
        runtime_home, runtime_licenses = build_java_runtime(target, out_dir)
        shutil.copytree(runtime_home, staging / "runtime", symlinks=True)
        shutil.copytree(runtime_licenses, staging / "licenses" / "java-runtime")
        if pack_id == "java":
            upstream_archive = download_release_asset(
                JDTLS_ASSET, out_dir.resolve() / ".cache" / "upstream-jdtls"
            )
            extracted = extract_java_distribution(upstream_archive, temp_root / "jdtls")
            if not (extracted / "plugins").is_dir() or not any(
                (extracted / "plugins").glob("org.eclipse.equinox.launcher_*.jar")
            ):
                raise RuntimeError("JDT LS distribution is missing its Equinox launcher")
            config_name = "config_win" if target.startswith("windows-") else (
                "config_mac" if target.startswith("macos-") else "config_linux"
            )
            if not (extracted / config_name).is_dir():
                raise RuntimeError(f"JDT LS distribution is missing {config_name}")
            shutil.copytree(extracted, server_root, symlinks=False)
            license_count = copy_java_distribution_licenses(
                server_root, staging / "licenses" / "jdtls"
            )
            entrypoint = write_java_launcher(staging, target)
            server_version = JDTLS_VERSION
            print(f"  included JDT LS {JDTLS_VERSION} ({license_count} license files)", flush=True)
        else:
            upstream_archive = download_release_asset(
                LEMMINX_ASSET, out_dir.resolve() / ".cache" / "upstream-lemminx"
            )
            server_root.mkdir(parents=True)
            jar_path = server_root / "lemminx.jar"
            shutil.copyfile(upstream_archive, jar_path)
            license_count = copy_lemminx_licenses(
                jar_path, staging / "licenses" / "lemminx"
            )
            entrypoint = write_lemminx_launcher(staging, target)
            server_version = LEMMINX_VERSION
            print(f"  included LemMinX {LEMMINX_VERSION} ({license_count} license files)", flush=True)
        archive_format = "zip" if target.startswith("windows-") else "tar.gz"
        archive_name = f"forge-lsp-{pack_id}-{target}.{archive_format}"
        archive_payload(staging, out_dir / archive_name, archive_format)
    return {
        "id": pack_id,
        "target": target,
        "serverVersion": server_version,
        "archive": archive_name,
        "entrypoint": entrypoint,
    }


def write_csharp_launcher(staging: Path, target: str) -> str:
    bin_directory = staging / "bin"
    bin_directory.mkdir(parents=True, exist_ok=True)
    if target.startswith("windows-"):
        entrypoint = "csharp-ls.cmd"
        launcher = (
            "@echo off\r\n"
            '"%~dp0..\\runtime\\CSharpLanguageServer.exe" %*\r\n'
            "exit /b %errorlevel%\r\n"
        )
    else:
        entrypoint = "csharp-ls"
        launcher = (
            "#!/bin/sh\n"
            'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
            'exec "$SCRIPT_DIR/../runtime/CSharpLanguageServer" "$@"\n'
        )
    launcher_path = bin_directory / entrypoint
    launcher_path.write_text(launcher)
    launcher_path.chmod(0o644 if target.startswith("windows-") else 0o755)
    return f"bin/{entrypoint}"


def build_dotnet_pack(pack_id: str, target: str, out_dir: Path, pack: dict) -> dict:
    if pack_id != "csharp":
        raise ValueError(f"Unsupported .NET pack: {pack_id}")
    if pack.get("upstreamVersion") != CSHARP_VERSION:
        raise RuntimeError(
            f"C# server is pinned to {CSHARP_VERSION}, got {pack.get('upstreamVersion')}"
        )
    with tempfile.TemporaryDirectory(prefix="forge-lsp-csharp-") as temp:
        temp_root = Path(temp)
        source_root = extract_csharp_source(
            cached_csharp_source(out_dir), temp_root / "source"
        )
        publish_root = temp_root / "publish"
        nuget_packages = out_dir.resolve() / ".cache" / "nuget-csharp"
        nuget_packages.mkdir(parents=True, exist_ok=True)
        environment = os.environ.copy()
        environment.update(
            {
                "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
                "DOTNET_NOLOGO": "1",
                "NUGET_PACKAGES": str(nuget_packages),
            }
        )
        project = source_root / "src" / "CSharpLanguageServer" / "CSharpLanguageServer.fsproj"
        subprocess.run(
            [
                "dotnet", "publish", str(project), "--configuration", "Release",
                "--runtime", DOTNET_RUNTIME_IDS[target], "--self-contained", "true",
                "-p:PublishSingleFile=true", "-p:UseAppHost=true",
                "-p:PublishReadyToRun=false", "--output", str(publish_root),
            ],
            cwd=source_root,
            check=True,
            env=environment,
        )
        server_binary = publish_root / (
            "CSharpLanguageServer.exe" if target.startswith("windows-")
            else "CSharpLanguageServer"
        )
        if not server_binary.is_file():
            raise RuntimeError(f"dotnet publish did not produce {server_binary.name}")

        archive_format = "zip" if target.startswith("windows-") else "tar.gz"
        archive_name = f"forge-lsp-{pack_id}-{target}.{archive_format}"
        staging = temp_root / "payload"
        runtime_directory = staging / "runtime"
        runtime_directory.mkdir(parents=True)
        for path in publish_root.iterdir():
            if path.is_file():
                shutil.copyfile(path, runtime_directory / path.name)
                (runtime_directory / path.name).chmod(
                    0o644 if target.startswith("windows-") else path.stat().st_mode & 0o777
                )
        entrypoint = write_csharp_launcher(staging, target)
        license_directory = staging / "licenses"
        collect_dotnet_licenses(source_root, publish_root, nuget_packages, license_directory)
        output_path = out_dir / archive_name
        archive_payload(staging, output_path, archive_format)

    return {
        "id": pack_id,
        "target": target,
        "serverVersion": CSHARP_VERSION,
        "archive": archive_name,
        "entrypoint": entrypoint,
    }


def install_npm_package(app_directory: Path, package_specifications: list[str]) -> None:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        raise RuntimeError("npm is required to build the Node.js language server pack")
    command = [
        npm,
        "install",
        "--omit=dev",
        "--no-audit",
        "--no-fund",
        "--no-update-notifier",
        *package_specifications,
    ]
    if os.name == "nt":
        completed = subprocess.run(
            subprocess.list2cmdline(command),
            cwd=app_directory,
            shell=True,
            check=False,
        )
    else:
        completed = subprocess.run(command, cwd=app_directory, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"npm install failed for: {' '.join(package_specifications)}")


def node_package_specifications(
    target: str,
    configuration: dict,
) -> list[str]:
    return [
        f"{configuration['package']}@{configuration['version']}",
        *configuration.get("extra_packages", []),
        *configuration.get("target_extra_packages", {}).get(target, []),
    ]


def node_package_overrides(target: str, configuration: dict) -> dict:
    return configuration.get("target_npm_overrides", {}).get(target, {})


def cached_npm_application(
    pack_id: str,
    target: str,
    out_dir: Path,
    configuration: dict,
) -> Path:
    package_specs = node_package_specifications(target, configuration)
    package_overrides = node_package_overrides(target, configuration)
    cache_data = {"packages": package_specs, "overrides": package_overrides}
    cache_key = hashlib.sha256(
        json.dumps(cache_data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:16]
    app_cache = out_dir / ".cache" / f"npm-{target}-{cache_key}"
    expected_script = (
        app_cache / "node_modules" / configuration["package"] / configuration["bin"]
    )
    if expected_script.is_file():
        return app_cache

    app_cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=f"npm-{pack_id}-{target}-", dir=app_cache.parent
    ) as temp:
        pending = Path(temp) / "app"
        pending.mkdir()
        if package_overrides:
            (pending / "package.json").write_text(
                json.dumps({"private": True, "overrides": package_overrides}, indent=2)
                + "\n"
            )
        install_npm_package(pending, package_specs)
        installed_script = (
            pending / "node_modules" / configuration["package"] / configuration["bin"]
        )
        if not installed_script.is_file():
            raise RuntimeError(
                f"npm package did not install expected server entrypoint: {installed_script}"
            )
        if app_cache.exists():
            shutil.rmtree(app_cache)
        shutil.move(str(pending), str(app_cache))
    return app_cache


def write_node_launcher(
    staging: Path,
    target: str,
    command: str,
    npm_package: str,
    entry_script: str,
) -> str:
    bin_directory = staging / "bin"
    bin_directory.mkdir(parents=True, exist_ok=True)
    is_windows = target.startswith("windows-")
    uses_bundled_typescript = npm_package == "typescript-language-server"
    uses_sql_shim = npm_package == "sql-language-server"
    if is_windows:
        entrypoint = command + ".cmd"
        if uses_bundled_typescript:
            proxy = staging / "app" / "forge-typescript-proxy.mjs"
            proxy.write_text(typescript_proxy_source())
            package_script = "..\\app\\forge-typescript-proxy.mjs"
        elif uses_sql_shim:
            proxy = staging / "app" / "forge-sql-proxy.cjs"
            proxy.write_text(sql_proxy_source(npm_package, entry_script))
            package_script = "..\\app\\forge-sql-proxy.cjs"
        else:
            package_script = "..\\app\\node_modules\\" + npm_package.replace("/", "\\") + "\\" + entry_script.replace("/", "\\")
        launcher = (
            "@echo off\r\n"
            f'"%~dp0..\\runtime\\node.exe" "%~dp0{package_script}"'
            " %*\r\n"
            "exit /b %errorlevel%\r\n"
        )
    else:
        entrypoint = command
        if uses_bundled_typescript:
            proxy = staging / "app" / "forge-typescript-proxy.mjs"
            proxy.write_text(typescript_proxy_source())
            package_script = "../app/forge-typescript-proxy.mjs"
        elif uses_sql_shim:
            proxy = staging / "app" / "forge-sql-proxy.cjs"
            proxy.write_text(sql_proxy_source(npm_package, entry_script))
            package_script = "../app/forge-sql-proxy.cjs"
        else:
            package_script = "../app/node_modules/" + npm_package + "/" + entry_script
        launcher = (
            "#!/bin/sh\n"
            'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
            f'exec "$SCRIPT_DIR/../runtime/node" "$SCRIPT_DIR/{package_script}"'
            ' "$@"\n'
        )
    launcher_path = bin_directory / entrypoint
    launcher_path.write_text(launcher)
    launcher_path.chmod(0o644 if is_windows else 0o755)
    return f"bin/{entrypoint}"


def typescript_proxy_source() -> str:
    return """import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import process from 'node:process';

const appDirectory = path.dirname(fileURLToPath(import.meta.url));
const serverPath = path.join(appDirectory, 'node_modules', 'typescript-language-server', 'lib', 'cli.mjs');
const child = spawn(process.execPath, [serverPath, ...process.argv.slice(2)], {
  stdio: ['pipe', 'pipe', 'inherit'],
});
let pending = Buffer.alloc(0);
let contentLength = null;

function send(frame) {
  child.stdin.write(`Content-Length: ${Buffer.byteLength(frame)}\\r\\n\\r\\n${frame}`);
}

process.stdin.on('data', (chunk) => {
  pending = Buffer.concat([pending, chunk]);
  while (true) {
    if (contentLength === null) {
      const separator = pending.indexOf('\\r\\n\\r\\n');
      if (separator < 0) return;
      const header = pending.subarray(0, separator).toString('ascii');
      const match = header.match(/(?:^|\\r\\n)Content-Length:\\s*(\\d+)/i);
      if (!match) {
        process.stderr.write('Forge TypeScript launcher received an invalid LSP header.\\n');
        process.exit(1);
        return;
      }
      contentLength = Number(match[1]);
      pending = pending.subarray(separator + 4);
    }
    if (pending.length < contentLength) return;
    const body = pending.subarray(0, contentLength).toString('utf8');
    pending = pending.subarray(contentLength);
    contentLength = null;
    try {
      const message = JSON.parse(body);
      if (message.method === 'initialize') {
        if (!message.params || typeof message.params !== 'object') message.params = {};
        if (!message.params.initializationOptions || typeof message.params.initializationOptions !== 'object') {
          message.params.initializationOptions = {};
        }
        let tsserver = message.params.initializationOptions.tsserver;
        if (!tsserver || typeof tsserver !== 'object') {
          tsserver = {};
          message.params.initializationOptions.tsserver = tsserver;
        }
        if (!tsserver.path && !tsserver.fallbackPath) {
          tsserver.fallbackPath = path.join(appDirectory, 'node_modules', 'typescript', 'lib');
        }
        send(JSON.stringify(message));
      } else {
        send(body);
      }
    } catch (error) {
      process.stderr.write(`Forge TypeScript launcher could not parse an LSP message: ${error}\\n`);
      process.exit(1);
      return;
    }
  }
});

process.stdin.on('end', () => child.stdin.end());
child.stdout.pipe(process.stdout);
child.on('error', (error) => {
  process.stderr.write(`Could not start TypeScript language server: ${error}\\n`);
  process.exit(1);
});
child.on('exit', (code, signal) => {
  process.exitCode = code ?? (signal ? 1 : 0);
});
child.stdout.on('end', () => process.exit(process.exitCode ?? 0));
"""


def sql_proxy_source(npm_package: str, entry_script: str) -> str:
    package_script = f"./node_modules/{npm_package}/{entry_script}"
    return (
        "console.time = () => {};\n"
        "console.timeEnd = () => {};\n"
        "console.log = (...args) => console.error(...args);\n"
        f"require({json.dumps(package_script)});\n"
    )


def cached_node_runtime(out_dir: Path, target: str) -> tuple[Path, Path]:
    cache_directory = out_dir / ".cache" / f"node-{NODE_RUNTIME_VERSION}-{target}"
    executable_name = NODE_RUNTIME_ASSETS[target][1]
    executable_path = cache_directory / executable_name
    license_path = cache_directory / "LICENSE-Node.js"
    if executable_path.is_file() and license_path.is_file():
        return executable_path, license_path

    cache_directory.mkdir(parents=True, exist_ok=True)
    url = f"https://nodejs.org/dist/{NODE_RUNTIME_VERSION}/{node_asset_name(target)}"
    executable, license_text = unpack_node_runtime(request_bytes(url), target)
    executable_path.write_bytes(executable)
    executable_path.chmod(0o755 if not target.startswith("windows-") else 0o644)
    license_path.write_bytes(license_text)
    return executable_path, license_path


def build_node_pack(pack_id: str, target: str, out_dir: Path) -> dict:
    configuration = NODE_PACKAGES[pack_id]
    with tempfile.TemporaryDirectory(prefix=f"forge-lsp-{pack_id}-") as temp:
        staging = Path(temp)
        app_cache = cached_npm_application(
            pack_id, target, out_dir, configuration
        )
        shutil.copytree(app_cache, staging / "app", symlinks=True)

        licenses = staging / "licenses"
        dependency_count = collect_npm_licenses(app_cache / "node_modules", licenses)
        runtime_binary, runtime_license = cached_node_runtime(out_dir, target)
        runtime_directory = staging / "runtime"
        runtime_directory.mkdir()
        bundled_node_name = "node.exe" if target.startswith("windows-") else "node"
        bundled_node = runtime_directory / bundled_node_name
        shutil.copyfile(runtime_binary, bundled_node)
        bundled_node.chmod(0o644 if target.startswith("windows-") else 0o755)
        (licenses / "LICENSE-Node.js").write_bytes(runtime_license.read_bytes())
        print(
            f"  bundled Node.js {NODE_RUNTIME_VERSION} and {dependency_count} npm licenses",
            flush=True,
        )
        entrypoint = write_node_launcher(
            staging,
            target,
            configuration["command"],
            configuration["package"],
            configuration["bin"],
        )
        output_path = out_dir / (
            f"forge-lsp-{pack_id}-{target}."
            f"{'zip' if target.startswith('windows-') else 'tar.gz'}"
        )
        archive_payload(
            staging,
            output_path,
            "zip" if target.startswith("windows-") else "tar.gz",
        )

    return {
        "id": pack_id,
        "target": target,
        "serverVersion": configuration["version"],
        "archive": output_path.name,
        "entrypoint": entrypoint,
    }
def archive_payload(
    source_directory: Path,
    output_path: Path,
    archive_format: str,
) -> None:
    files = sorted(
        path
        for path in source_directory.rglob("*")
        if path.is_file() and not path.is_symlink()
    )
    for file_path in files:
        safe_relative_path(file_path.relative_to(source_directory).as_posix())

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if archive_format == "zip":
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file_path in files:
                relative = file_path.relative_to(source_directory).as_posix()
                info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                mode = stat.S_IMODE(file_path.stat().st_mode)
                info.create_system = 3
                info.external_attr = (mode & 0xFFFF) << 16
                archive.writestr(info, file_path.read_bytes())
    elif archive_format == "tar.gz":
        with tarfile.open(output_path, "w:gz", format=tarfile.PAX_FORMAT) as archive:
            for file_path in files:
                relative = file_path.relative_to(source_directory).as_posix()
                info = archive.gettarinfo(str(file_path), arcname=relative)
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                info.mtime = 0
                with file_path.open("rb") as source:
                    archive.addfile(info, source)
    else:
        raise ValueError(f"Unsupported archive format: {archive_format}")


def write_server_files(
    staging: Path,
    pack_id: str,
    target: str,
    command: str,
    binary: bytes,
) -> str:
    """Install an upstream binary and return the Forge-compatible entrypoint."""
    bin_directory = staging / "bin"
    bin_directory.mkdir(parents=True, exist_ok=True)
    is_windows = target.startswith("windows-")
    extension = ".exe" if is_windows else ""

    if pack_id == "markdown":
        native_name = "markdown-oxide" + extension
        native_binary = bin_directory / native_name
        native_binary.write_bytes(binary)
        native_binary.chmod(0o644 if is_windows else 0o755)
        launcher_name = command + (".cmd" if is_windows else "")
        if is_windows:
            launcher = (
                "@echo off\r\n"
                f'"%~dp0{native_name}"\r\n'
                "exit /b %errorlevel%\r\n"
            )
        else:
            launcher = (
                "#!/bin/sh\n"
                'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
                f'exec "$SCRIPT_DIR/{native_name}"\n'
            )
        launcher_path = bin_directory / launcher_name
        launcher_path.write_text(launcher)
        launcher_path.chmod(0o755)
        return f"bin/{launcher_name}"

    if pack_id == "php":
        native_name = "php-lsp" + extension
        native_binary = bin_directory / native_name
        native_binary.write_bytes(binary)
        native_binary.chmod(0o644 if is_windows else 0o755)
        launcher_name = command + (".cmd" if is_windows else "")
        if is_windows:
            launcher = (
                "@echo off\r\n"
                f'"%~dp0{native_name}"\r\n'
                "exit /b %errorlevel%\r\n"
            )
        else:
            launcher = (
                "#!/bin/sh\n"
                'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
                f'exec "$SCRIPT_DIR/{native_name}"\n'
            )
        launcher_path = bin_directory / launcher_name
        launcher_path.write_text(launcher)
        launcher_path.chmod(0o755)
        return f"bin/{launcher_name}"

    if pack_id == "kotlin":
        native_name = "kotlin-analyzer" + extension
        native_binary = bin_directory / native_name
        native_binary.write_bytes(binary)
        native_binary.chmod(0o644 if is_windows else 0o755)
        launcher_name = command + (".cmd" if is_windows else "")
        if is_windows:
            launcher = (
                "@echo off\r\n"
                f'"%~dp0{native_name}"\r\n'
                "exit /b %errorlevel%\r\n"
            )
        else:
            launcher = (
                "#!/bin/sh\n"
                'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
                f'exec "$SCRIPT_DIR/{native_name}"\n'
            )
        launcher_path = bin_directory / launcher_name
        launcher_path.write_text(launcher)
        launcher_path.chmod(0o755)
        return f"bin/{launcher_name}"

    if pack_id == "cmake":
        native_name = "neocmakelsp" + extension
        native_binary = bin_directory / native_name
        native_binary.write_bytes(binary)
        native_binary.chmod(0o644 if is_windows else 0o755)
        if is_windows:
            entrypoint = command + ".cmd"
            launcher = (
                "@echo off\r\n"
                f'"%~dp0{native_name}" stdio %*\r\n'
                "exit /b %errorlevel%\r\n"
            )
        else:
            entrypoint = command
            launcher = (
                "#!/bin/sh\n"
                'SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\n'
                f'exec "$SCRIPT_DIR/{native_name}" stdio "$@"\n'
            )
        launcher_path = bin_directory / entrypoint
        launcher_path.write_text(launcher)
        launcher_path.chmod(0o755)
        return f"bin/{entrypoint}"

    executable_name = command + extension
    executable_path = bin_directory / executable_name
    executable_path.write_bytes(binary)
    executable_path.chmod(0o755 if not is_windows else 0o644)
    return f"bin/{executable_name}"


def extract_clangd_zip(archive_path: Path, target: str) -> tuple[bytes, dict[str, bytes], bytes]:
    binary_candidates = []
    resource_files = {}
    license_text = None
    seen = set()
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            relative = safe_relative_path(member.filename.rstrip("/"))
            if relative.as_posix() in seen:
                raise RuntimeError(f"clangd archive contains duplicate path: {member.filename}")
            seen.add(relative.as_posix())
            if member.is_dir():
                continue
            mode = member.external_attr >> 16
            if mode & 0o170000 == 0o120000:
                raise RuntimeError(f"clangd archive contains a symlink: {member.filename}")
            parts = relative.parts
            basename = relative.name.lower()
            content = archive.read(member)
            if basename in {"clangd", "clangd.exe"}:
                binary_candidates.append(content)
            elif basename in {"license.txt", "license"}:
                license_text = content
            else:
                resource_start = next(
                    (index for index in range(len(parts) - 1) if parts[index:index + 2] == ("lib", "clang")),
                    None,
                )
                if resource_start is not None:
                    resource_path = PurePosixPath(*parts[resource_start:]).as_posix()
                    resource_files[resource_path] = content
    if len(binary_candidates) != 1 or not resource_files or license_text is None:
        raise RuntimeError(
            "clangd release archive must contain one clangd executable, "
            "its builtin headers, and LICENSE.TXT"
        )
    binary = binary_candidates[0]
    validate_binary_target(binary, target)
    return binary, resource_files, license_text


def extract_clangd_tar_xz(archive_path: Path, target: str) -> tuple[bytes, dict[str, bytes], bytes]:
    binary_candidates = []
    resource_files = {}
    license_text = None
    seen = set()
    with tarfile.open(archive_path, mode="r:xz") as archive:
        for member in archive.getmembers():
            relative = safe_relative_path(member.name.rstrip("/"))
            if relative.as_posix() in seen:
                raise RuntimeError(f"LLVM archive contains duplicate path: {member.name}")
            seen.add(relative.as_posix())
            if not member.isfile():
                continue
            parts = relative.parts
            basename = relative.name.lower()
            source = archive.extractfile(member)
            if source is None:
                raise RuntimeError(f"Could not read LLVM archive entry: {member.name}")
            content = source.read()
            if basename in {"clangd", "clangd.exe"}:
                binary_candidates.append(content)
            elif basename in {"license.txt", "license"}:
                license_text = content
            else:
                resource_start = next(
                    (index for index in range(len(parts) - 1) if parts[index:index + 2] == ("lib", "clang")),
                    None,
                )
                if resource_start is not None:
                    resource_path = PurePosixPath(*parts[resource_start:]).as_posix()
                    resource_files[resource_path] = content
    if len(binary_candidates) != 1 or not resource_files or license_text is None:
        raise RuntimeError(
            "LLVM archive must contain one clangd executable, "
            "its builtin headers, and LICENSE.TXT"
        )
    binary = binary_candidates[0]
    validate_binary_target(binary, target)
    return binary, resource_files, license_text


def pypi_release_asset(package: str, version: str, filename: str, expected_sha256: str) -> dict:
    api_url = f"https://pypi.org/pypi/{package}/{version}/json"
    release = json.loads(request_bytes(api_url))
    asset = next((item for item in release["urls"] if item["filename"] == filename), None)
    if asset is None:
        raise RuntimeError(f"Pinned PyPI release is missing {filename}")
    actual_sha256 = asset.get("digests", {}).get("sha256")
    if actual_sha256 != expected_sha256:
        raise RuntimeError(
            f"PyPI SHA-256 mismatch for {filename}: "
            f"expected {expected_sha256}, got {actual_sha256}"
        )
    return {
        "name": filename,
        "browser_download_url": asset["url"],
        "digest": f"sha256:{actual_sha256}",
        "size": asset["size"],
    }


def extract_clangd_wheel(archive_path: Path, target: str) -> tuple[bytes, dict[str, bytes], bytes]:
    binary_candidates = []
    resource_files = {}
    license_text = None
    seen = set()
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            relative = safe_relative_path(member.filename.rstrip("/"))
            if relative.as_posix() in seen:
                raise RuntimeError(f"clangd wheel contains duplicate path: {member.filename}")
            seen.add(relative.as_posix())
            if member.is_dir():
                continue
            mode = member.external_attr >> 16
            if mode & 0o170000 == 0o120000:
                raise RuntimeError(f"clangd wheel contains a symlink: {member.filename}")
            parts = relative.parts
            basename = relative.name.lower()
            if parts[-3:] == ("data", "bin", "clangd") or parts[-3:] == (
                "data", "bin", "clangd.exe"
            ):
                binary_candidates.append(archive.read(member))
            elif basename in {"license.txt", "license"} and any(
                part.endswith(".dist-info") for part in parts
            ):
                license_text = archive.read(member)
            else:
                resource_start = next(
                    (
                        index
                        for index in range(len(parts) - 2)
                        if parts[index:index + 3] == ("data", "lib", "clang")
                    ),
                    None,
                )
                if resource_start is not None:
                    resource_path = PurePosixPath(*parts[resource_start + 1:]).as_posix()
                    resource_files[resource_path] = archive.read(member)
    if len(binary_candidates) != 1 or not resource_files or license_text is None:
        raise RuntimeError(
            "clangd wheel must contain one clangd executable, "
            "its builtin headers, and LICENSE.TXT"
        )
    binary = binary_candidates[0]
    validate_binary_target(binary, target)
    return binary, resource_files, license_text


def build_clangd_pack(target: str, out_dir: Path, pack: dict) -> dict:
    version = pack["upstreamVersion"]
    if version != CLANGD_VERSION:
        raise RuntimeError(f"clangd pack is pinned to {CLANGD_VERSION}, got {version}")
    asset_name = CLANGD_WHEEL_ASSETS[target]
    asset = pypi_release_asset(
        "clangd-bin", version, asset_name, CLANGD_WHEEL_SHA256[target]
    )
    source_archive = download_release_asset(asset, out_dir.resolve() / ".cache" / "upstream-clangd")
    binary, resource_files, license_text = extract_clangd_wheel(source_archive, target)

    is_windows = target.startswith("windows-")
    executable_name = "clangd.exe" if is_windows else "clangd"
    archive_format = "zip" if is_windows else "tar.gz"
    archive_name = f"forge-lsp-c-cpp-{target}.{archive_format}"
    with tempfile.TemporaryDirectory(prefix="forge-lsp-clangd-") as temp:
        staging = Path(temp)
        binary_directory = staging / "bin"
        binary_directory.mkdir()
        executable = binary_directory / executable_name
        executable.write_bytes(binary)
        executable.chmod(0o644 if is_windows else 0o755)
        for relative, content in resource_files.items():
            safe_relative_path(relative)
            destination = staging.joinpath(*PurePosixPath(relative).parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
        license_directory = staging / "licenses"
        license_directory.mkdir()
        (license_directory / "LICENSE.TXT").write_bytes(license_text)
        output_path = out_dir / archive_name
        archive_payload(staging, output_path, archive_format)

    return {
        "id": "c-cpp",
        "target": target,
        "serverVersion": version,
        "archive": archive_name,
        "entrypoint": f"bin/{executable_name}",
    }


def build(out_dir: Path, selected_targets: set[str] | None = None) -> list[dict]:
    catalog = json.loads((ROOT / "catalog.json").read_text())
    by_id = {pack["id"]: pack for pack in catalog["packs"]}
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts = []
    if selected_targets is None and any(
        by_id[pack_id].get("packagingStatus", "ready") == "ready"
        for pack_id in (*JAVA_PACKS, *RUBY_PACKS)
    ):
        raise RuntimeError(
            "Java and Ruby packs require a native target build; "
            "pass --targets on the matching runner"
        )

    for pack_id, targets in ASSET_MAP.items():
        if by_id[pack_id].get("packagingStatus", "ready") != "ready":
            continue
        if selected_targets is None and set(targets) != set(TARGETS):
            raise RuntimeError(
                f"Pack {pack_id} is marked ready but does not declare all targets"
            )
        if pack_id == "c-cpp":
            for target in TARGETS:
                if selected_targets is not None and target not in selected_targets:
                    continue
                print(f"Building clangd/{target} and its builtin headers", flush=True)
                artifacts.append(build_clangd_pack(target, out_dir, by_id[pack_id]))
            continue
        release = upstream_release(
            REPOSITORIES[pack_id], by_id[pack_id].get("upstreamVersion")
        )
        repository = REPOSITORIES[pack_id]
        assets_by_name = {asset["name"]: asset for asset in release["assets"]}
        licenses = release_license_files(pack_id, repository, release["tag_name"])
        command = by_id[pack_id]["command"]

        for target, asset_name in targets.items():
            if selected_targets is not None and target not in selected_targets:
                continue
            print(f"Building {pack_id}/{target} from {release['tag_name']}", flush=True)
            upstream_asset = assets_by_name.get(asset_name)
            if asset_name == "source-build" and pack_id in {"markdown", "php", "kotlin"}:
                with tempfile.TemporaryDirectory(prefix="forge-lsp-source-build-") as temp:
                    install_root = Path(temp) / "install"
                    package_name = {
                        "markdown": "markdown-oxide",
                        "php": "php-lsp",
                        "kotlin": "kotlin-analyzer",
                    }[pack_id]
                    executable_name = package_name + (".exe" if target.startswith("windows-") else "")
                    expected_executable = install_root / "bin" / executable_name
                    subprocess.run(
                        [
                            "cargo",
                            "install",
                            "--locked",
                            "--git",
                            f"https://github.com/{repository}",
                            "--tag",
                            release["tag_name"],
                            package_name,
                            "--root",
                            str(install_root),
                        ],
                        check=True,
                        env=source_build_environment(pack_id, target),
                    )
                    if not expected_executable.is_file():
                        raise RuntimeError(
                            f"{package_name} {target} source build produced no executable"
                        )
                    binary = expected_executable.read_bytes()
            elif upstream_asset is None:
                raise RuntimeError(
                    f"{repository}@{release['tag_name']} has no {asset_name}"
                )
            else:
                payload = request_bytes(upstream_asset["browser_download_url"])
                binary = upstream_binary(pack_id, asset_name, payload)
            validate_binary_target(binary, target)
            is_windows = target.startswith("windows-")
            archive_format = "zip" if is_windows else "tar.gz"
            archive_name = f"forge-lsp-{pack_id}-{target}.{archive_format}"

            with tempfile.TemporaryDirectory(prefix="forge-lsp-pack-") as temp:
                staging = Path(temp)
                entrypoint = write_server_files(
                    staging, pack_id, target, command, binary
                )
                license_directory = staging / "licenses"
                license_directory.mkdir()
                for name, content in licenses.items():
                    (license_directory / name).write_bytes(content)
                output_path = out_dir / archive_name
                archive_payload(staging, output_path, archive_format)

            artifacts.append(
                {
                    "id": pack_id,
                    "target": target,
                    "serverVersion": release["tag_name"],
                    "archive": archive_name,
                    "entrypoint": entrypoint,
                }
            )

    for pack_id in GO_MODULES:
        pack = by_id[pack_id]
        if pack.get("packagingStatus", "ready") != "ready":
            continue
        if selected_targets is None and set(GO_TARGETS) != set(TARGETS):
            raise RuntimeError(
                f"Go pack {pack_id} is marked ready but does not declare all targets"
            )
        for target in TARGETS:
            if target not in (selected_targets or set(TARGETS)):
                continue
            print(f"Building {pack_id}/{target} with the pinned Go module", flush=True)
            artifacts.append(build_go_pack(pack_id, target, out_dir, pack))

    for pack_id in DOTNET_PACKS:
        pack = by_id[pack_id]
        if pack.get("packagingStatus", "ready") != "ready":
            continue
        if selected_targets is None and set(DOTNET_RUNTIME_IDS) != set(TARGETS):
            raise RuntimeError(
                f".NET pack {pack_id} is marked ready but does not declare all targets"
            )
        for target in TARGETS:
            if target not in (selected_targets or set(TARGETS)):
                continue
            print(f"Building {pack_id}/{target} as a self-contained .NET app", flush=True)
            artifacts.append(build_dotnet_pack(pack_id, target, out_dir, pack))

    for pack_id in JAVA_PACKS:
        pack = by_id[pack_id]
        if pack.get("packagingStatus", "ready") != "ready":
            continue
        for target in TARGETS:
            if target not in (selected_targets or set(TARGETS)):
                continue
            print(f"Building {pack_id}/{target} with its packaged Java runtime", flush=True)
            artifacts.append(build_java_pack(pack_id, target, out_dir, pack))

    for pack_id in RUBY_PACKS:
        pack = by_id[pack_id]
        if pack.get("packagingStatus", "ready") != "ready":
            continue
        for target in TARGETS:
            if target not in (selected_targets or set(TARGETS)):
                continue
            print(f"Building {pack_id}/{target} with target Ruby gems", flush=True)
            artifacts.append(build_ruby_pack(target, out_dir, pack))

    selected_node_targets = selected_targets or set(TARGETS)
    for pack_id in NODE_PACKAGES:
        pack = by_id[pack_id]
        if pack.get("packagingStatus", "ready") != "ready":
            continue
        for target in TARGETS:
            if target not in selected_node_targets:
                continue
            print(
                f"Building {pack_id}/{target} from npm {NODE_PACKAGES[pack_id]['version']}",
                flush=True,
            )
            artifacts.append(build_node_pack(pack_id, target, out_dir))

    (out_dir / "build-index.json").write_text(
        json.dumps({"packs": artifacts}, indent=2) + "\n"
    )
    return artifacts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--packs",
        nargs="+",
        choices=tuple((*ASSET_MAP, *GO_MODULES, *DOTNET_PACKS, *JAVA_PACKS, *RUBY_PACKS, *NODE_PACKAGES)),
    )
    parser.add_argument("--targets", nargs="+", choices=TARGETS)
    args = parser.parse_args()
    if args.packs or args.targets:
        index_path = args.out_dir / "build-index.json"
        preserved = []
        if index_path.is_file():
            preserved = [
                artifact
                for artifact in json.loads(index_path.read_text())["packs"]
                if not (
                    (args.packs is None or artifact["id"] in args.packs)
                    and (args.targets is None or artifact["target"] in args.targets)
                )
            ]
        previous = dict(ASSET_MAP)
        previous_go = dict(GO_MODULES)
        previous_dotnet = dict(DOTNET_PACKS)
        previous_java = dict(JAVA_PACKS)
        previous_ruby = dict(RUBY_PACKS)
        previous_node = dict(NODE_PACKAGES)
        try:
            for pack_id in tuple(ASSET_MAP):
                if args.packs is not None and pack_id not in args.packs:
                    del ASSET_MAP[pack_id]
            for pack_id in tuple(GO_MODULES):
                if args.packs is not None and pack_id not in args.packs:
                    del GO_MODULES[pack_id]
            for pack_id in tuple(DOTNET_PACKS):
                if args.packs is not None and pack_id not in args.packs:
                    del DOTNET_PACKS[pack_id]
            for pack_id in tuple(JAVA_PACKS):
                if args.packs is not None and pack_id not in args.packs:
                    del JAVA_PACKS[pack_id]
            for pack_id in tuple(RUBY_PACKS):
                if args.packs is not None and pack_id not in args.packs:
                    del RUBY_PACKS[pack_id]
            for pack_id in tuple(NODE_PACKAGES):
                if args.packs is not None and pack_id not in args.packs:
                    del NODE_PACKAGES[pack_id]
            artifacts = build(
                args.out_dir,
                set(args.targets) if args.targets is not None else None,
            )
        finally:
            ASSET_MAP.clear()
            ASSET_MAP.update(previous)
            GO_MODULES.clear()
            GO_MODULES.update(previous_go)
            DOTNET_PACKS.clear()
            DOTNET_PACKS.update(previous_dotnet)
            JAVA_PACKS.clear()
            JAVA_PACKS.update(previous_java)
            RUBY_PACKS.clear()
            RUBY_PACKS.update(previous_ruby)
            NODE_PACKAGES.clear()
            NODE_PACKAGES.update(previous_node)
        artifacts.extend(preserved)
        index_path.write_text(json.dumps({"packs": artifacts}, indent=2) + "\n")
    else:
        artifacts = build(args.out_dir)
        print(f"Packaged {len(artifacts)} target artifacts into {args.out_dir}")


if __name__ == "__main__":
    main()
