# OmniClone — Roadmap Design (Vertical Slice)

**Date:** 2026-03-07
**Approach:** Vertical Slice — build the full E2E flow first, then expand.
**MVP Target:** CLI completo (sin GUI)
**APK Scope v1:** APK único (Split APK diferido a Fase 5)

## Architecture

```
core/    → Motor (ADB, Apktool, Signer, Manifest, CloneEngine)
cli/     → Command-line interface (argparse)
gui/     → Desktop UI (CustomTkinter) — Fase 4
utils/   → Logger, config, helpers
```

**Data flow:** Device → Extract APK → Decompile → Modify Manifest/Strings → Recompile → Sign → Install

`CloneEngine` orchestrates the pipeline. For batch, it iterates N times with dynamic suffixes.

## Phases

### Fase 1 — Single Clone E2E
Create `CloneEngine` that orchestrates the full pipeline for a single clone.
CLI command `clone` runs the complete flow.
Validate tool availability (ADB, Apktool, Java) before starting.
Real device testing.

### Fase 2 — Batch Clone
CLI command `batch-clone` generates N copies with dynamic suffixes.
Configurable naming patterns ("AppName Clone 1", etc.).
Sequential mass install via ADB.
Automatic cleanup of temp files in `workspace/`.

### Fase 3 — CLI Robusto
`check-deps` command to verify all tools are installed.
Progress feedback with `rich`.
File-based logging with rotation.
Descriptive error handling (what failed, why, how to fix).
Config file (`.omniclone.toml`) for tool paths, output dir, defaults.

### Fase 4 — GUI con CustomTkinter
Dark mode main window with 3 panels: Device, Apps, Cloning.
Source selector: local APK (file picker) or device app (app list).
Clone controls: base name, count, custom suffix.
Real progress bar connected to engine callbacks.
Threading to keep GUI responsive.

### Fase 5 — Advanced Features
Split APK support (.xapk/.apks).
Icon modification with color filters (Pillow).
APK validation before install (anti-crash).
Packaging: PyInstaller (.exe), AppImage (Linux).
GitHub release with CI, README, screenshots.

## Current State

| Component | Status |
|---|---|
| ADB Wrapper | ✅ Base done |
| Apktool Wrapper | ✅ Base done |
| Signer Wrapper | ✅ Base done |
| ManifestEditor | ✅ Base done |
| CloneEngine | ❌ Fase 1 |
| CLI clone | ❌ Fase 1 |
| CLI batch-clone | ❌ Fase 2 |
| Config/Deps | ❌ Fase 3 |
| GUI | ❌ Fase 4 |
| Split APK | ❌ Fase 5 |

## Decisions

- **Package manager:** uv
- **GUI:** CustomTkinter
- **Code quality:** Ruff + pre-commit
- **License:** GPL-3.0
- **Testing:** pytest, real device available
