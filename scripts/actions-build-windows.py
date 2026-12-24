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

Configure qtbase separately. Other modules inherit the installed configuration
via qt-configure-module. Both use Ninja Multi-Config with RelWithDebInfo and Debug.
"""

import argparse
import hashlib
import os
import shutil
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

# OpenSSL 3 as Qt's installer offers it. Qt Network's features depend on its headers;
# at run time the TLS plugin loads OpenSSL, so nothing links against this copy.
OPENSSL = (
    "https://download.qt.io/online/qtsdkrepository/windows_x86/desktop/tools_opensslv3_x64/"
    "qt.tools.opensslv3.win_x64/3.0.16-1openssl_3.0.16_prebuild_x64.7z",
    "c0185c2be6b23b53568dbc70a8ea33f1f27e5cd4afa0f5ada57a3b829f55acb8",
)

# The private Qt Gui headers our qtbase patches change.
GUI_PRIVATE_HEADERS = (
    "src/gui/rhi/qdxgivsyncservice_p.h",
    "src/gui/text/qfontengine_p.h",
    "src/gui/text/freetype/qfontengine_ft_p.h",
    "src/gui/text/windows/qwindowsfontenginedirectwrite_p.h",
)


def run(cmd, cwd=None, env=None):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, check=True)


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


def openssl_root(work: Path) -> Path:
    dest = work / "openssl"
    if not dest.exists():
        url, expected = OPENSSL
        request = urllib.request.Request(url, headers={"User-Agent": "acestudio-qt-framework"})
        with urllib.request.urlopen(request, timeout=300) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"SHA-256 mismatch for {url}")
        archive = work / "openssl.7z"
        archive.write_bytes(data)
        dest.mkdir()
        run(["cmake", "-E", "tar", "xf", archive], cwd=dest)
        archive.unlink()
    return dest / "Win_x64"


def defines(header: Path) -> list:
    return sorted(line.strip() for line in header.read_text().splitlines() if line.startswith("#define"))


def check_network_features(build: Path, prefix: Path, version: str) -> None:
    """The rebuilt Qt Network replaces the official one, so it must have its features."""
    include = prefix / "include/QtNetwork"
    for name, installed in (("qtnetwork-config.h", include),
                            ("qtnetwork-config_p.h", include / version / "QtNetwork/private")):
        # Configure writes both here; the build's include dir gets them only when it builds.
        ours, official = defines(build / "src/network" / name), defines(installed / name)
        if ours != official:
            raise SystemExit(f"{name} differs from the official build's: "
                             f"{sorted(set(ours) ^ set(official))}")


def rebuild_qtbase(work: Path, version: str, vulkan: Path) -> None:
    # The DXGI service lives in Gui and its callback runs in the Windows plugin; the
    # HTTP/2 fix is in Network.
    # Keep the rest of the official qtbase, including its TLS backends.
    source = work / "src" / "qtbase"
    build = work / "build" / "qtbase"
    prefix = work / "prefix"
    build.mkdir(parents=True, exist_ok=True)
    run([source / "configure.bat", "-prefix", prefix, "-opensource", "-confirm-license",
         "-debug-and-release", "-force-debug-info", "-opengl", "dynamic", "-vulkan", "-openssl-runtime",
         "-nomake", "examples", "-nomake", "tests", "--", f"-DVulkan_INCLUDE_DIR={vulkan}",
         f"-DOPENSSL_ROOT_DIR={openssl_root(work)}"],
        cwd=build)
    check_network_features(build, prefix, version)
    # Debug tools such as bin/Debug/qvkgen.exe need bin/Qt6Cored.dll.
    env = os.environ.copy()
    env["PATH"] = str(build / "bin") + os.pathsep + env["PATH"]
    for config, suffix in (("RelWithDebInfo", ""), ("Debug", "d")):
        run(["cmake", "--build", ".", "--config", config, "--target", "Gui", "Network",
             "QWindowsIntegrationPlugin"], cwd=build, env=env)
        for rel in (f"bin/Qt6Gui{suffix}.dll", f"bin/Qt6Gui{suffix}.pdb", f"lib/Qt6Gui{suffix}.lib",
                    f"bin/Qt6Network{suffix}.dll", f"bin/Qt6Network{suffix}.pdb", f"lib/Qt6Network{suffix}.lib",
                    f"plugins/platforms/qwindows{suffix}.dll", f"plugins/platforms/qwindows{suffix}.pdb"):
            shutil.copy2(build / rel, prefix / rel)

    # Ship the declarations that match the import library.
    for header in GUI_PRIVATE_HEADERS:
        shutil.copy2(source / header, prefix / "include/QtGui" / version / "QtGui/private" / Path(header).name)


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
                     if p.is_dir() and (p.name != "qtbase" or args.qt == "6.12.1"))
    run([sys.executable, "-I", ROOT / "scripts" / "prepare-sources.py", "--qt", args.qt,
         "--out", work / "src", *modules])

    vulkan = vulkan_include_dir(work)
    if "qtbase" in modules:
        rebuild_qtbase(work, args.qt, vulkan)
        modules.remove("qtbase")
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
