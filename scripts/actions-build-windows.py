#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Timedomain Inc.
# SPDX-License-Identifier: MIT
"""Build the Windows Qt that ACE Studio ships on a GitHub Actions runner: the
official MSVC 2022 x86_64 binaries, with each patched module rebuilt from
patched source and installed over them, as BUILDING.md describes.

Only for the Windows workflow (.github/workflows/windows.yml), which builds
from scratch on a fresh runner. Don't use it for a build anywhere else: follow
BUILDING.md and write the commands for that machine, reusing what it already
has. Change this script as the workflow needs.

    python scripts/actions-build-windows.py --qt 6.12.1 --work C:\\qtw

Run it in an x64 MSVC developer environment (vcvars64) with CMake and Ninja on
PATH. Keep the work dir short: Qt's paths run deep. It ends with:

    <work>/prefix   the Qt, PDBs moved out
    <work>/pdb      every PDB, in the prefix's layout

The rebuild matches the official configuration, which qt-configure-module
inherits from the installed qtbase (debug-and-release as RelWithDebInfo and
Debug, debug info forced on); the generator is Ninja Multi-Config, as Qt's.
"""

import argparse
import hashlib
import os
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The official qtbase is built with Vulkan, so its QRhi headers need vulkan.h when
# another module builds against them. Khronos' headers are enough; the SDK isn't.
VULKAN_HEADERS = (
    "https://github.com/KhronosGroup/Vulkan-Headers/archive/refs/tags/vulkan-sdk-1.4.363.0.tar.gz",
    "4a078be12bef21cfebc09d878b77a63cff9d68f899254a0b00d0e37ef73e7f7e",
)


def run(cmd, cwd=None):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, check=True)


def vulkan_include_dir(work: Path) -> Path:
    dest = work / "vulkan-headers"
    if not dest.exists():
        url, expected = VULKAN_HEADERS
        request = urllib.request.Request(url, headers={"User-Agent": "acestudio-qt-framework"})
        with urllib.request.urlopen(request, timeout=300) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"SHA-256 mismatch for {url}")
        archive = work / "vulkan-headers.tar.gz"
        archive.write_bytes(data)
        with tarfile.open(archive) as tf:
            top = tf.getnames()[0].split("/")[0]
            tf.extractall(work, filter="tar") if sys.version_info >= (3, 12) else tf.extractall(work)
        archive.unlink()
        (work / top).rename(dest)
    return dest / "include"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--qt", required=True, help="Qt version, e.g. 6.12.1")
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    prefix, pdb = work / "prefix", work / "pdb"

    if not (prefix / "bin").exists():
        run([sys.executable, "-I", ROOT / "scripts" / "fetch-qt-binaries.py", "--qt", args.qt, "--out", work])

    modules = sorted(p.name for p in (ROOT / "qt" / args.qt / "patches").iterdir()
                     if p.is_dir() and p.name != "qtbase")
    run([sys.executable, "-I", ROOT / "scripts" / "prepare-sources.py", "--qt", args.qt,
         "--out", work / "src", *modules])

    vulkan = vulkan_include_dir(work)
    for module in modules:
        build = work / "build" / module
        build.mkdir(parents=True, exist_ok=True)
        run([prefix / "bin" / "qt-configure-module.bat", work / "src" / module, "--",
             "-G", "Ninja Multi-Config", "-DQT_BUILD_TESTS=OFF", "-DQT_BUILD_EXAMPLES=OFF",
             "-DFEATURE_clangcpp=OFF", f"-DVulkan_INCLUDE_DIR={vulkan}"], cwd=build)
        run(["cmake", "--build", "."], cwd=build)
        for config in ("RelWithDebInfo", "Debug"):
            run(["cmake", "--install", ".", "--config", config], cwd=build)

    # The rebuilt PDBs replace the official ones in the symbols tree.
    moved = 0
    for path in prefix.rglob("*.pdb"):
        dest = pdb / path.relative_to(prefix)
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(path, dest)
        moved += 1
    print(f"moved {moved} PDBs from the prefix into {pdb}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
