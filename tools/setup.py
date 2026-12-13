#!/usr/bin/env python3
"""Install the pinned GBDK release and a local emulator venv (no root needed)."""
from pathlib import Path
import os
import platform
import subprocess
import tarfile
import urllib.request
import venv

VERSION = "4.6.0"
PROJECT = Path(__file__).resolve().parents[1]
TOOLS = PROJECT.parent / "toolchains"


def main():
    system, machine = platform.system(), platform.machine().lower()
    assets = {
        ("Linux", "x86_64"): "gbdk-linux64.tar.gz",
        ("Darwin", "x86_64"): "gbdk-macos.tar.gz",
        ("Darwin", "arm64"): "gbdk-macos-arm64.tar.gz",
    }
    asset = assets.get((system, machine))
    if asset is None:
        raise SystemExit("Install a GBDK release manually and set GBDK_HOME; see README.md.")
    sdk = TOOLS / f"gbdk-{VERSION}"
    if not (sdk / "bin/lcc").exists():
        TOOLS.mkdir(exist_ok=True)
        archive = TOOLS / f"{asset.removesuffix('.tar.gz')}-{VERSION}.tar.gz"
        if not archive.exists():
            url = f"https://github.com/gbdk-2020/gbdk-2020/releases/download/{VERSION}/{asset}"
            print(f"Downloading {url}", flush=True)
            partial = archive.with_suffix(".part")
            urllib.request.urlretrieve(url, partial)
            partial.replace(archive)
        import tempfile
        with tempfile.TemporaryDirectory(dir=TOOLS) as temp:
            with tarfile.open(archive) as tar:
                tar.extractall(temp, filter="data")
            Path(temp, "gbdk").rename(sdk)
        for binary in (sdk / "bin").iterdir():
            if binary.is_file():
                binary.chmod(binary.stat().st_mode | 0o111)
    environment = PROJECT / ".venv"
    if not (environment / "bin/python").exists():
        venv.EnvBuilder(with_pip=True).create(environment)
    subprocess.run([os.fspath(environment / "bin/python"), "-m", "pip",
                    "--disable-pip-version-check", "--no-cache-dir", "install",
                    "-r", os.fspath(PROJECT / "requirements-dev.txt")], check=True)
    print(f"Ready. GBDK_HOME={sdk}\nRun: make -C {PROJECT} test")


if __name__ == "__main__":
    main()
