<!--
SPDX-FileCopyrightText: 2026 Timedomain Inc.
SPDX-License-Identifier: MIT
-->

# acestudio-qt-framework

The Qt that [ACE Studio](https://acestudio.ai) ships, as a patch series on top of the official Qt release sources, with the scripts that build it. Qt's open-source licenses require an application that ships a modified Qt to make the modified source available; this repository is that source.

## What is patched, and why

| Module | Patch | Why |
| --- | --- | --- |
| qtbase | `0001-Keep-macOS-13-working-…` | Qt 6.12 requires macOS 14; ACE Studio still supports macOS 13. |
| qtbase | `0002-Cocoa-an-application-modal-popup-…` | On macOS, a modal popup shown as a window of its own closes on a press outside it, as on the other platforms. |
| qtbase | `0003-Cocoa-apply-Qt-NoTitleBarBackgroundHint-…` | On Intel Macs, a window that asks for a title bar without a background gets one without it, as on Apple silicon. |
| qtbase | `0004-rhi-d3d-Keep-adapter-refcounts-when-…` | On Windows, closing a window after a screen lock or monitor wake no longer stops other windows from repainting. |
| qtbase | `0005-rhi-d3d-Do-not-lose-update-requests-…` | On Windows, a window keeps repainting when its display is replaced. |
| qtbase | `0006-Guard-COLRv1-paint-graph-traversal-…` | Fixes CVE-2026-124650: a crafted color font can no longer overflow the stack. |
| qtbase | `0007-tst_http2-add-test-…`, `0008-QHttpNetworkConnectionChannel-set-switchedToHttp2-…` | Fixes CVE-2026-134946: a reply deleted after an HTTP/2 reconnect is no longer used after it is freed. |
| qtdeclarative | `0001-QQmlJSImporter-don-t-pass-a-reference-…` | Fixes an intermittent `qmlcachegen` crash. |
| qtdeclarative | `0002-QQuickPopupWindow-close-the-whole-menu-chain-…` | Pressing the title of an open menu bar menu closes it again. |
| qtdeclarative | `0003-QQuickItem-a-pointer-event-reaches-an-item-…` | An item that lies outside its parent takes pointer events, however it came to lie there. |
| qtdeclarative | `0004-QtQml-Don-t-ask-self-references-for-…` | Debug builds no longer assert when validating imports in compiled QML with inline components. |
| qtwebengine (Chromium) | `0001-Allow-disabling-Blink-scheduler-throttling-…` | Ported from Electron: a page can be told it is shown while hidden. |
| qtwebengine (Chromium) | `0002-Allow-keeping-a-RenderWidgetHost-from-being-hidden` | Ported from Electron: a page's widgets can be kept shown. |
| qtwebengine | `0003-WebEngineView-a-backgroundThrottling-property` | A hidden page can be kept from being throttled, per view, as Electron's `backgroundThrottling` option does. |
| qtwebengine | `0004-Show-a-web-view-s-frame-at-the-size-it-was-drawn-…` | While a web view grows, it shows its last frame at the size it was drawn and fills the rest with the page's background, as Chromium does, instead of stale or stretched rows. |
| qtwebengine (Chromium) | `0005-Show-a-resized-web-view-s-new-content-without-a-dead…` | Adapted from Chromium 150: on macOS too, a resized web view shows the page's new-size frame as soon as it is drawn, as on Windows and Linux. |
| qtwebengine | `0006-Synchronize-a-web-view-s-visual-properties-once-per-…` | A resized web view synchronizes its size with the page once per step instead of twice. |

The patches are in `qt/<version>/patches/<module>/` (Qt WebEngine's in `qtwebengine/<version>/patches/`), and each one's message explains the change.

## Building

[`BUILDING.md`](BUILDING.md) is the recipe: the sources, the configure options, the module sets and the archives. Fetching and verifying the sources and packaging the archives are scripts in `scripts/`. Each build is tagged `qt-<version>-<target>-<revision>` on the commit it was built from, and a Qt WebEngine build `qtwebengine-<version>-qt<qt version>-<target>-<revision>`.

## License

The recipe and the scripts are MIT. Each patch is under the license of the Qt files it modifies, as its message states. The license texts are in `LICENSES/`.
