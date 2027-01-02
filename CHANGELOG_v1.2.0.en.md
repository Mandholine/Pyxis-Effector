# Pyxis Effector v1.2.0 (Beta) — Summary of Changes

This release lets you update Pyxis from within the app, adds OpenType shaping with HarfBuzz, and documents the local API.

### New Features
* **In-app updates:** Pyxis tells you when a new version is available, downloads it, verifies its integrity (SHA-256) and installs it, with no need to download the app by hand. The app closes to install; afterwards, reload automations in Aegisub (`Automation > Rescan`).
* **OpenType shaping with HarfBuzz:** Portable glyph substitution (`GSUB`) and kerning (`GPOS`), falling back to FreeType when HarfBuzz is not available.
* **API documentation:** New panel at `/docs` showing what each local API endpoint does, receives and returns, with its specification at `/openapi.json`.

### Improvements
* **Cross-platform font resolution:** Better font face and index identification on Linux (`fontconfig`) and optional native CoreText resolution on macOS.
* **Kerning:** FreeType kerning restored as a fallback when `kerning` is on and `spacing` is 0.

### Security
* The local API rejects requests whose `Host` header is not your own computer.

### Update Notice
* From v1.1.9 or earlier, install this version by hand one last time. Later versions can be installed from the app.
