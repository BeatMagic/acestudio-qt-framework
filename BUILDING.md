<!--
SPDX-FileCopyrightText: 2026 Timedomain Inc.
SPDX-License-Identifier: MIT
-->

# Building

The recipe for every archive ACE Studio ships from this repository. It fixes what makes a build what it is: the sources, the patches, the configure options, the module sets, and the archives. The mechanical steps are scripts: fetching and verifying sources, fetching the official Windows binaries, packaging. The build in between is written here rather than scripted, because how to run it depends on what the machine already has. Write the commands for the machine at hand.

## Before you start: reuse what's there

These builds are large, Qt WebEngine above all (Chromium, built once per architecture on macOS and once per configuration on Windows). Before starting cold, work out whether something already on the machine can be reused without the result linking wrong:

- **Build trees.** A new Qt patch release changes Qt's headers, so the Qt modules rebuild in full anyway. Chromium doesn't include Qt's headers, so with the same Qt WebEngine version an existing tree rebuilds only the parts that build against Qt. Reuse a tree when its sources, configure options and target match. Before you build on it, bring every input that changed up to date: the sources (a new version or patch set), the Qt install it builds against, and stale files in an install that will be packaged. The packaging scripts take files from the install manifests, so leftovers in the install don't reach an archive. A reused Windows tree also needs `cmake .` re-run (see below).
- **Downloads.** Source archives, Qt's Windows binaries and the Vulkan headers are pinned by hash, so a copy already on disk is as good as a fresh one. Point `prepare-sources.py` at it as a mirror (`file://…`, laid out as download.qt.io is).
- **Remember and clean up.** Keep note of where build trees and downloads live and what each holds (an agent: in its memory), so the next build finds them. Delete what no longer matches anything still to be built: an old version's install, a tree for a WebEngine version that's been replaced, downloads no pin refers to.

`prepare-sources.py` leaves a module directory that already exists as it is, and the Windows build skips fetching the official binaries when the prefix exists. On a reused work dir, delete whatever must change first.

## Sources

`scripts/prepare-sources.py` fetches the official archives, checks each against its pinned SHA-256 (`qt/<version>/SHA256SUMS`, `qtwebengine/<version>/SHA256SUMS`), and applies the patches (`qt/<version>/patches/<module>/`, `qtwebengine/<version>/patches/`). Any mirror works, because of the hashes.

To pin a new Qt version, take each archive's SHA-256 from the `.mirrorlist` page download.qt.io serves beside it. Qt publishes only MD5 sums for Qt WebEngine: check the archive against those, then pin its SHA-256.

## macOS

Universal (`x86_64;arm64`), macOS 13 deployment target, with Xcode (plus its Metal Toolchain component for Qt WebEngine), CMake and Ninja. The packaging scripts expect the work dir laid out as `<work>/src`, `<work>/build/<module>`, `<work>/install`.

### Qt

Modules: qtbase, then qtshadertools, qtsvg, qtimageformats, qtdeclarative, qtwebsockets, qttools, qttranslations, each built and installed before the next.

```sh
<work>/src/qtbase/configure -prefix <work>/install -release -force-debug-info -separate-debug-info \
    -nomake tests -nomake examples -openssl-runtime -- \
    -G Ninja "-DCMAKE_OSX_ARCHITECTURES=x86_64;arm64" -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 \
    -DOPENSSL_ROOT_DIR=<OpenSSL 3 headers>

# every other module, from <work>/build/<module>:
<work>/install/bin/qt-configure-module <work>/src/<module> -- -G Ninja -DQT_BUILD_TESTS=OFF -DQT_BUILD_EXAMPLES=OFF
```

Package with `scripts/package-macos.sh <version> <revision> <work>`. It archives the whole install, so run it before Qt WebEngine installs into it, or against a work dir holding a copy of the install from before (an APFS clone, `cp -Rc`, is instant).

### Qt WebEngine

Qt WebChannel (from the Qt sources of the same version), then Qt WebEngine, against the install above and into it. Chromium's build also needs Node.js 18 or later, gperf, and a Python 3 with html5lib.

```sh
<work>/install/bin/qt-configure-module <work>/src/qtwebchannel -- -G Ninja -DQT_BUILD_TESTS=OFF -DQT_BUILD_EXAMPLES=OFF

<work>/install/bin/qt-configure-module <work>/src/qtwebengine -webengine-proprietary-codecs -- -G Ninja \
    -DQT_BUILD_TESTS=OFF -DQT_BUILD_EXAMPLES=OFF \
    -DFEATURE_qtpdf_build=OFF -DFEATURE_qtwebengine_widgets_build=OFF \
    -DPython3_EXECUTABLE=<python with html5lib>
```

Package with `scripts/package-webengine-macos.sh <qt version> <webengine version> <revision> <work>`.

## Windows

MSVC 2022, x64, in an x64 developer environment (vcvars64) with CMake and Ninja. Keep the work dir's path short: Qt's and Chromium's paths run deep. The packaging scripts expect `<work>/prefix`, `<work>/pdb`, `<work>/build/<module>`.

### Qt

The official binaries, with each patched module rebuilt from patched source and installed over them. The Windows workflow does all of this on GitHub Actions (`scripts/actions-build-windows.py`).

1. `scripts/fetch-qt-binaries.py --qt <version> --out <work>` lays out the official binaries in `<work>/prefix` and their PDBs in `<work>/pdb`.
2. Use Khronos' `Vulkan-Headers` at tag `vulkan-sdk-1.4.363.0` (SHA-256 `4a078be12bef21cfebc09d878b77a63cff9d68f899254a0b00d0e37ef73e7f7e`), since the official qtbase is built with Vulkan.
3. For Qt 6.12.1, rebuild Qt Gui, Qt Network and the Windows platform plugin from freshly patched qtbase sources. Qt Network needs OpenSSL 3 headers to come out with the official one's features: use the `openssl_3.0.16_prebuild_x64.7z` Qt's installer offers (`tools_opensslv3_x64` on download.qt.io, SHA-256 `c0185c2be6b23b53568dbc70a8ea33f1f27e5cd4afa0f5ada57a3b829f55acb8`). From a separate qtbase build directory run:

   ```bat
   <work>\src\qtbase\configure.bat -prefix <work>\prefix -opensource -confirm-license ^
       -debug-and-release -force-debug-info -opengl dynamic -vulkan -openssl-runtime ^
       -nomake examples -nomake tests ^
       -- -DVulkan_INCLUDE_DIR=<Vulkan-Headers>\include -DOPENSSL_ROOT_DIR=<OpenSSL>\Win_x64
   set "PATH=%CD%\bin;%PATH%"
   cmake --build . --config RelWithDebInfo --target Gui Network QWindowsIntegrationPlugin
   cmake --build . --config Debug --target Gui Network QWindowsIntegrationPlugin
   ```

   Configure writes `qtnetwork-config.h` and `qtnetwork-config_p.h` to the build's `src/network`. They must define the same features as the prefix's `include/QtNetwork/qtnetwork-config.h` and `include/QtNetwork/6.12.1/QtNetwork/private/qtnetwork-config_p.h`; if they differ, the configure line or a dependency is off, and the rebuilt Qt Network would lack API the official one has.

   Copy both configurations of `bin/Qt6Gui.dll`, `lib/Qt6Gui.lib`, `bin/Qt6Network.dll`, `lib/Qt6Network.lib` and `plugins/platforms/qwindows.dll`, plus each DLL's PDB, from the build tree to the same paths under the prefix (Debug adds a `d` to each stem). Copy the private headers the patches change, qtbase's `src/gui/rhi/qdxgivsyncservice_p.h`, `src/gui/text/qfontengine_p.h`, `src/gui/text/freetype/qfontengine_ft_p.h` and `src/gui/text/windows/qwindowsfontenginedirectwrite_p.h`, to `include/QtGui/6.12.1/QtGui/private/` under the prefix. Leave the rest of the official qtbase installed. Qt 6.12.0 has only macOS qtbase patches and skips this step.
4. Rebuild each remaining module with a patch directory from freshly patched sources:

   ```bat
   <work>\prefix\bin\qt-configure-module.bat <work>\src\<module> -- -G "Ninja Multi-Config" ^
       -DQT_BUILD_TESTS=OFF -DQT_BUILD_EXAMPLES=OFF -DFEATURE_clangcpp=OFF ^
       -DVulkan_INCLUDE_DIR=<Vulkan-Headers>\include
   ```

   Build, then install both configurations (`--config RelWithDebInfo`, then `--config Debug`).
5. Move every `*.pdb` from the prefix into `<work>/pdb`, at the same relative path, replacing the official ones.

Package with `scripts/package-windows.py --qt <version> --revision <revision> --work <work>`.

### Qt WebEngine

Qt WebChannel, then Qt WebEngine, against `<work>/prefix` and into it, both configurations. Package the Qt first: Qt WebEngine installs into the same prefix. Chromium's build also needs Node.js 18 or later, gperf, win_flex and win_bison (or flex and bison), and a Python 3 with html5lib.

On a localized Windows, Chromium's build needs `PYTHONUTF8=1`, a UTF-8 console code page (65001, input and output), and `VSLANG=1033` with Visual Studio's English language pack installed: ninja only recognizes cl's English `/showIncludes` prefix.

```bat
<work>\prefix\bin\qt-configure-module.bat <work>\src\qtwebchannel -- -G "Ninja Multi-Config" ^
    -DQT_BUILD_TESTS=OFF -DQT_BUILD_EXAMPLES=OFF -DVulkan_INCLUDE_DIR=<Vulkan-Headers>\include

<work>\prefix\bin\qt-configure-module.bat <work>\src\qtwebengine -webengine-proprietary-codecs -- -G "Ninja Multi-Config" ^
    -DQT_BUILD_TESTS=OFF -DQT_BUILD_EXAMPLES=OFF -DVulkan_INCLUDE_DIR=<Vulkan-Headers>\include ^
    -DFEATURE_qtpdf_build=OFF -DFEATURE_qtwebengine_widgets_build=OFF ^
    -DPython3_EXECUTABLE=<python with html5lib>
```

Chromium is built once per configuration, and Qt WebEngine links only once both are. On a reused tree, re-run `cmake .` first: a Qt targets file globs its per-configuration files, which CMake doesn't track, so a configuration installed into the prefix since the tree was configured is missed, and its links fall back to another configuration's import library. Install both configurations, copying each one's `install_manifest.txt` to `install_manifest-<config>.txt` right after its install.

Package with `scripts/package-webengine-windows.py --qt <version> --webengine <version> --revision <revision> --work <work>`. It also fails when a debug binary imports a release Qt DLL or the other way round.

## Revisions and tags

A build is named `qt-<version>-<target>-<revision>` or `qtwebengine-<version>-qt<qt version>-<target>-<revision>`, as its archives are: a Qt WebEngine build is made against one Qt version, and its revisions count from 1 for each. The revision goes up whenever the patch set, the configure options, the module set, or the archives' contents change; rewording this file alone needs no build. Tag the commit a build was made from with its name.
