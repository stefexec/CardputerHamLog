# Application Store Publish Record

Keep this file in the application project root. Update it when package
metadata, listing copy, assets, privacy choices, or submission status changes.

Portal: <https://dev.cardputer.cc/#/upload>

## Package

- Debian package path: `build/hamlog_0.1.2_arm64.deb`
- Package: `hamlog`
- Version: `0.1.2`
- Architecture: `arm64`
- Maintainer: `Gurkenwerfer <stefan@gurk.dev>`
- APPLaunch desktop path: `/usr/share/APPLaunch/applications/hamlog.desktop`
- Executable path: `/usr/share/APPLaunch/bin/hamlog`

## Source and Ownership

- Public source repository: `https://github.com/stefexec/CardputerHamLog`
- Expected GitHub uploader/owner: `stefexec`
- Hide uploader email: `true`

## Listing

- Application name: `HamLog`
- One-line summary (maximum 80 characters): `Ham Radio Log for Cardputer Zero`
- Description: `Portable Ham Radio QSO logger for Cardputer Zero with ADIF export, band statistics, multi-language UI, country flags, and HamDB/QRZ callsign lookup. SOTA, POTA and contest modes with dupe check per band and mode. New in 0.1.2: battery saving with automatic display off, status bar with clock and battery level, cleaner layout with last QSO and today's count, standard ADIF modes and submodes, more bands, and many fixes so no QSO gets lost. Existing logs keep working.`
- Categories (maximum 6): `Radio & Comms`

## Assets

- 256 x 256 source icon: `assets/hamlog.png`
- Icon packaged in `.deb`: `share/images/hamlog.png`
- Screenshot 1 (320 x 170): `assets/1.png`
- Screenshot 2 (320 x 170): `assets/2.png`
- Screenshot 3 (320 x 170): `assets/3.png`
- Screenshot 4 (320 x 170): `assets/4.png`

## Preflight

- [x] `.deb` exists and can be parsed.
- [x] Control fields contain Package, Version, Architecture, and Maintainer.
- [x] Architecture is appropriate for the package (`arm64`).
- [x] APPLaunch `.desktop`, executable, and PNG icon exist inside the package.
- [x] Package name ownership and update version are valid.
- [x] Listing copy and categories have been reviewed.
- [x] Four clean 320 x 170 baseline screenshots exist.
- [x] No credentials, tokens, or private server details are embedded.
- [x] The user explicitly approved external submission.

## Submission Result

- Status: `submitted, waiting for the automatic merge`
- Submit with: `czdev publish --deb build/hamlog_0.1.2_arm64.deb`
- Release URL: <https://github.com/stefexec/CardputerHamLog/releases/tag/v0.1.2>
- Tracking or pull-request URL: <https://github.com/CardputerZero/packages/pull/1934>

### Previous: 0.1.1

- Status: `published`
- Submitted at: `2026-11-19T23:54:13Z`, merged at `2026-11-20T11:04:10Z`
- Release URL: <https://github.com/stefexec/CardputerHamLog/releases/tag/v0.1.1>
- Tracking or pull-request URL: <https://github.com/CardputerZero/packages/pull/526>
