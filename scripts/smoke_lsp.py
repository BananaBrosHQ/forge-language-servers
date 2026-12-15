#!/usr/bin/env python3
"""Run initialize and completion requests against native language packs."""

import argparse
import json
import os
import queue
import subprocess
import threading
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path, PureWindowsPath

try:
    from scripts.build_native_packs import safe_relative_path
except ModuleNotFoundError:  # `python scripts/smoke_lsp.py` in CI.
    from build_native_packs import safe_relative_path


FIXTURES = {
    "typescript": (
        "sample.js",
        "function greet(name) { return name.toUpperCase(); }\ngre",
        1,
        3,
    ),
    "json": (
        "package.json",
        '{"name":"forge","dependencies":{"',
        0,
        len('{"name":"forge","dependencies":{"'),
    ),
    "html": ("index.html", "<html><body><div cla", 0, len("<html><body><div cla")),
    "css": ("styles.css", ".sample { col", 0, len(".sample { col")),
    "python": (
        "main.py",
        "def greet(name: str) -> str:\n    return name.up",
        1,
        len("    return name.up"),
    ),
    "go": (
        "main.go",
        "package main\nfunc Greet() string { return \"hello\" }\nfunc main() { Gree }\n",
        2,
        len("func main() { Gree"),
    ),
    "sql": ("query.sql", "SELECT ", 0, len("SELECT ")),
    "php": (
        "index.php",
        "<?php\nfunction greet(string $name): string { return strtoupper($name); }\ngre",
        2,
        len("gre"),
    ),
    "kotlin": (
        "Main.kt",
        "fun greet(name: String) = name.uppercase()\nfun main() { gre }\n",
        1,
        len("fun main() { gre"),
    ),
    "yaml": ("config.yaml", "server:\n  host: ", 1, len("  host: ")),
    "shellscript": (
        "build.sh",
        "#!/usr/bin/env bash\necho \"$HO",
        1,
        len('echo "$HO'),
    ),
    "rust": ("src/main.rs", "fn main() { let rustSmoke = 1; rustSm }", 0, 36),
    "markdown": ("README.md", "# Forge smoke\n\n[ref](Fo", 2, 8),
    "dockerfile": ("Dockerfile", "FROM alpine:3.21\nRUN ec", 1, 6),
    "cmake": (
        "CMakeLists.txt",
        "cmake_minimum_required(VERSION 3.20)\nproject(ForgeSmoke)\nset(ForgeOption O)",
        2,
        18,
    ),
    "makefile": ("Makefile", "build:\n\t@echo smoke\nall: bu", 2, 7),
    "c-cpp": ("main.cpp", "struct ForgeWidget {};\nint main() { ForgeW }\n", 1, len("int main() { ForgeW")),
    "csharp": (
        "Program.cs",
        "using System;\nclass ForgeSmoke { static void Main() { Console. } }\n",
        1,
        len("class ForgeSmoke { static void Main() { Console."),
    ),
    "xml": ("document.xml", "<catalog><item na", 0, len("<catalog><item na")),
    "java": (
        "Main.java",
        "class Main { public static void main(String[] args) { System. } }\n",
        0,
        len("class Main { public static void main(String[] args) { System."),
    ),
    "ruby": (
        "sample.rb",
        "forge_widget = 1\nforge_wid",
        1,
        len("forge_wid"),
    ),
}

LANGUAGE_IDS = {"c-cpp": "cpp"}

SUPPORT_FILES = {
    "go": {"go.mod": "module forge-smoke\n\ngo 1.27.0\n"},
    "csharp": {
        "ForgeSmoke.csproj": (
            "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup>"
            "<TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>\n"
        ),
    },
}


class LspTransport:
    def __init__(self, process: subprocess.Popen):
        self.process = process
        self.chunks: queue.Queue[bytes | None] = queue.Queue()
        self.buffer = bytearray()
        self.content_length = None
        threading.Thread(target=self._read_output, daemon=True).start()

    def _read_output(self) -> None:
        while True:
            chunk = os.read(self.process.stdout.fileno(), 65536)
            if not chunk:
                self.chunks.put(None)
                return
            self.chunks.put(chunk)

    def receive(self, timeout: float) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.content_length is None:
                separator = self.buffer.find(b"\r\n\r\n")
                if separator >= 0:
                    headers = bytes(self.buffer[:separator]).decode("ascii", errors="replace")
                    for header in headers.split("\r\n"):
                        if header.lower().startswith("content-length:"):
                            self.content_length = int(header.split(":", 1)[1].strip())
                    del self.buffer[: separator + 4]
                    if self.content_length is None:
                        raise RuntimeError(
                            f"language server emitted an invalid LSP header: {headers!r}"
                        )
            if self.content_length is not None and len(self.buffer) >= self.content_length:
                payload = bytes(self.buffer[: self.content_length])
                del self.buffer[: self.content_length]
                self.content_length = None
                return json.loads(payload)
            try:
                chunk = self.chunks.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                break
            if chunk is None:
                raise RuntimeError("language server closed stdout")
            self.buffer.extend(chunk)
        raise TimeoutError("timed out waiting for a language server response")


def send_message(process: subprocess.Popen, message: dict) -> None:
    payload = json.dumps(message, separators=(",", ":")).encode()
    process.stdin.write(f"Content-Length: {len(payload)}\r\n\r\n".encode())
    process.stdin.write(payload)
    process.stdin.flush()


def response_for(transport: LspTransport, request_id: int, timeout: float) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        message = transport.receive(deadline - time.monotonic())
        if message.get("id") == request_id:
            return message
    raise TimeoutError(f"timed out waiting for LSP request {request_id}")


def windows_executable_cleanup_command(executable_path: Path | str) -> list[str]:
    path = str(executable_path).replace("'", "''")
    name = PureWindowsPath(str(executable_path)).name.replace("'", "''")
    script = (
        f"$target = [System.IO.Path]::GetFullPath('{path}'); "
        f"Get-CimInstance Win32_Process -Filter \"Name = '{name}'\" | "
        "Where-Object { $_.ExecutablePath -and "
        "[String]::Equals($_.ExecutablePath, $target, "
        "[StringComparison]::OrdinalIgnoreCase) } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
        "-ErrorAction SilentlyContinue }"
    )
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]


def stop_server_process(
    process: subprocess.Popen,
    *,
    executable_path: Path | str | None = None,
    windows: bool | None = None,
) -> None:
    is_windows = os.name == "nt" if windows is None else windows
    if is_windows:
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if executable_path is not None:
            subprocess.run(
                windows_executable_cleanup_command(executable_path),
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    elif process.poll() is None:
        process.terminate()

    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)


def smoke_pack(pack: dict, artifact: dict, dist_dir: Path) -> None:
    filename = artifact["archive"]
    archive_path = dist_dir / filename
    entrypoint = artifact["entrypoint"]
    target = artifact["target"]

    file_name, content, line, character = FIXTURES[pack["id"]]
    with tempfile.TemporaryDirectory(prefix=f"forge-lsp-smoke-{pack['id']}-") as temp:
        root = Path(temp)
        package = root / "package"
        if filename.endswith(".zip"):
            with zipfile.ZipFile(archive_path) as archive:
                members = [
                    (item.filename, item.is_dir(), (item.external_attr >> 16) & 0o7777, item)
                    for item in archive.infolist()
                ]
                seen = set()
                for name, is_directory, mode, member in members:
                    relative = safe_relative_path(name.rstrip("/"))
                    if relative.as_posix() in seen:
                        raise RuntimeError(f"duplicate archive path: {name}")
                    seen.add(relative.as_posix())
                    if is_directory:
                        continue
                    if mode & 0o170000 == 0o120000:
                        raise RuntimeError(f"unsupported archive entry: {name}")
                    destination = package.joinpath(*relative.parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(archive.read(member))
                    if mode:
                        destination.chmod(mode & 0o777)
        else:
            with tarfile.open(archive_path, "r:gz") as archive:
                seen = set()
                for member in archive.getmembers():
                    relative = safe_relative_path(member.name.rstrip("/"))
                    if relative.as_posix() in seen:
                        raise RuntimeError(f"duplicate archive path: {member.name}")
                    seen.add(relative.as_posix())
                    if member.isdir():
                        continue
                    if not member.isfile():
                        raise RuntimeError(f"unsupported archive entry: {member.name}")
                    source = archive.extractfile(member)
                    if source is None:
                        raise RuntimeError(f"could not read {member.name}")
                    destination = package.joinpath(*relative.parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(source.read())
                    destination.chmod(member.mode)
        executable = package.joinpath(*safe_relative_path(entrypoint).parts)
        if not executable.is_file():
            raise RuntimeError(f"{pack['id']} archive is missing {entrypoint}")
        workspace = root / "workspace"
        workspace.mkdir()
        for support_name, support_content in SUPPORT_FILES.get(pack["id"], {}).items():
            support_path = workspace / support_name
            support_path.parent.mkdir(parents=True, exist_ok=True)
            support_path.write_text(support_content)
        source_path = workspace / file_name
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_text(content)
        stderr_path = root / "server.stderr"
        with stderr_path.open("wb") as stderr:
            command = [str(executable), *pack["args"]]
            shell = target.startswith("windows-") and executable.suffix.lower() == ".cmd"
            if shell:
                command = '"' + str(executable) + '"'
                if pack["args"]:
                    command += " " + " ".join(pack["args"])
            process = subprocess.Popen(
                command,
                cwd=workspace,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=stderr,
                bufsize=0,
                shell=shell,
            )
            transport = LspTransport(process)
            try:
                root_uri = workspace.as_uri()
                send_message(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "processId": process.pid,
                            "rootUri": root_uri,
                            "capabilities": {
                                "textDocument": {
                                    "completion": {
                                        "completionItem": {"snippetSupport": True}
                                    }
                                },
                                "workspace": {"workspaceFolders": True},
                            },
                            "workspaceFolders": [{"uri": root_uri, "name": "smoke"}],
                        },
                    },
                )
                initialized = response_for(transport, 1, 45)
                if "error" in initialized:
                    raise RuntimeError(f"initialize failed: {initialized['error']}")
                capabilities = initialized.get("result", {}).get("capabilities", {})
                if "completionProvider" not in capabilities:
                    raise RuntimeError("server did not advertise completion support")

                send_message(
                    process,
                    {"jsonrpc": "2.0", "method": "initialized", "params": {}},
                )
                send_message(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "method": "textDocument/didOpen",
                        "params": {
                            "textDocument": {
                                "uri": source_path.as_uri(),
                                "languageId": LANGUAGE_IDS.get(
                                    pack["id"], pack["languageIds"][0]
                                ),
                                "version": 1,
                                "text": content,
                            }
                        },
                    },
                )
                send_message(
                    process,
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "textDocument/completion",
                        "params": {
                            "textDocument": {"uri": source_path.as_uri()},
                            "position": {"line": line, "character": character},
                        },
                    },
                )
                completion = response_for(transport, 2, 45)
                if "error" in completion:
                    raise RuntimeError(f"completion failed: {completion['error']}")
                result = completion.get("result")
                if result is not None and not isinstance(result, (list, dict)):
                    raise RuntimeError(f"invalid completion result: {type(result).__name__}")
                if pack["id"] == "ruby":
                    items = result if isinstance(result, list) else (result or {}).get("items", [])
                    labels = {item.get("label") for item in items if isinstance(item, dict)}
                    if "forge_widget" not in labels:
                        raise RuntimeError(
                            f"Ruby completion omitted the local method: {sorted(labels)}"
                        )

                send_message(
                    process,
                    {"jsonrpc": "2.0", "id": 3, "method": "shutdown", "params": None},
                )
                response_for(transport, 3, 10)
                if os.name == "nt":
                    # A Windows launcher can exit while a child still holds the
                    # extracted executable open, so kill the whole tree before cleanup.
                    forced_stop = True
                    stop_server_process(process, executable_path=executable)
                    process.stdin.close()
                else:
                    send_message(
                        process,
                        {"jsonrpc": "2.0", "method": "exit", "params": None},
                    )
                    process.stdin.close()
                    forced_stop = False
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        forced_stop = True
                        stop_server_process(process, executable_path=executable)
                if not forced_stop and process.returncode != 0:
                    raise RuntimeError(
                        f"server exited with status {process.returncode}"
                    )
            except Exception:
                stop_server_process(process, executable_path=executable)
                stderr.flush()
                details = stderr_path.read_text(errors="replace")
                raise RuntimeError(f"{pack['id']} smoke failed; stderr:\n{details}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist-dir", type=Path, default=Path("dist"))
    parser.add_argument("--target", choices=("linux-x64", "linux-arm64", "macos-x64", "macos-arm64", "windows-x64", "windows-arm64"), default="linux-x64")
    parser.add_argument("--packs", nargs="+", choices=tuple(FIXTURES))
    args = parser.parse_args()
    catalog = json.loads((Path(__file__).resolve().parents[1] / "catalog.json").read_text())
    packs = {pack["id"]: pack for pack in catalog["packs"]}
    index = json.loads((args.dist_dir / "build-index.json").read_text())
    smoke_targets = {
        artifact["id"]: artifact
        for artifact in index["packs"]
        if artifact["target"] == args.target
        and (args.packs is None or artifact["id"] in args.packs)
    }
    expected_packs = set(FIXTURES) if args.packs is None else set(args.packs)
    if set(smoke_targets) != expected_packs:
        raise RuntimeError(
            f"{args.target} smoke target set mismatch: {sorted(smoke_targets)}"
        )
    for pack_id, artifact in smoke_targets.items():
        print(f"Smoke testing {pack_id}/{args.target}", flush=True)
        smoke_pack(packs[pack_id], artifact, args.dist_dir)
    print(f"LSP initialize/completion smoke passed for {len(smoke_targets)} packs on {args.target}")


if __name__ == "__main__":
    main()
