# WhatsApp Binary Patching — Learnings Report

**Date:** 2026-03-07
**Branch:** `feat/whatsapp-clone-pipeline`
**Status:** Blocked — packed native libraries

---

## Objective

Create N functional WhatsApp clones running simultaneously on a physical Android device by binary-patching the APK to change its package name, bypassing signature verification, and installing each clone independently.

## What Works

1. **Sort-order-preserving replacement** — Changing only the last character of the app segment (`whatsapp` → `whatsapq`) keeps the DEX string table sorted and avoids the `Out-of-order string_ids` verifier error.
2. **DEX checksum repair** — After patching DEX bytes, recalculating SHA-1 (bytes `0x20→EOF`) then Adler32 (bytes `0x0C→EOF`) produces a valid DEX file.
3. **Binary manifest patching** (UTF-16LE) — Blind replacement of the app segment in the compiled `AndroidManifest.xml` correctly renames the package, all components, permissions, and authorities.
4. **Split APK merging** — Pulling all splits (`base.apk` + `split_config.arm64_v8a.apk` + `split_config.xhdpi.apk`) and merging them into a single ZIP brings native `.so` files into the patchable APK.
5. **Signature bypass hook** — A smali-based hook injected as `classes2.dex` + original certificate stored as an asset intercepts `PackageManager.getPackageInfo()` to return the original signing certificate.
6. **The patched APK installs and launches successfully** on a Moto G22 (Android 12).

## What Doesn't Work (Current Blocker)

**`ClassNotFoundException: com.whatsapp.infra.logging.Log`** thrown from native code during `JNI_OnLoad`.

### Root Cause

WhatsApp packs its real native libraries inside a container file called `libs.so`. This is **not** a regular shared library — it's a compressed archive loaded by `WhatsAppLibLoader`. The actual `.so` files with JNI `FindClass("com/whatsapp/...")` calls are compressed inside this container and cannot be reached by simple binary string replacement on the outer ZIP entries.

When the packed libraries are unpacked at runtime, they call `FindClass("com/whatsapp/infra/logging/Log")`, but the DEX has already been renamed to `com/whatsapq/...`, causing the ClassNotFoundException.

### Evidence

- `strings` analysis on the patched APK shows zero occurrences of `com.whatsapp.infra.logging` — the string exists only inside the packed container.
- The 5 replacements found in `.so` files were only in metadata/ELF headers, not in the actual JNI class references.

## Approaches Tried and Discarded

| # | Approach | Result | Why It Failed |
|---|----------|--------|---------------|
| 1 | Rename to `clone001` in manifest + DEX | `Bad checksum` | DEX checksums not recalculated |
| 2 | Fix checksums after rename | `Out-of-order string_ids` | `clone001` sorts before `whatsapp` ('c' < 'w') |
| 3 | Selective AXML patching (rename only non-class strings) | `INSTALL_FAILED_DUPLICATE_PERMISSION` | Heuristic missed SCREAMING_SNAKE permissions |
| 4 | Refined heuristic (recognize UPPER_SNAKE as permissions) | `INSTALL_FAILED_CONFLICTING_PROVIDER` | Provider authorities with PascalCase look like class names |
| 5 | Full AXML tree parser (track attribute→string-index usage) | `INSTALL_FAILED_CONFLICTING_PROVIDER` | Shared string pool entries: `android:name` and `android:authorities` point to same index |
| 6 | Sort-preserving replacement (change last char only) | `UnsatisfiedLinkError` | JNI methods in `.so` files still reference old names |
| 7 | Merge split APKs + patch `.so` files | `ClassNotFoundException` | Real `.so` files packed inside `libs.so` container |

## Key Technical Learnings

### DEX File Format

- **String table must be sorted** in MUTF-8 order. Any rename that changes sort position breaks the verifier.
- **Header layout:** offset `0x08` = Adler32 checksum (of `0x0C→EOF`), offset `0x0C` = SHA-1 signature (of `0x20→EOF`).
- **Safe patching strategy:** same-length replacement where the new string sorts immediately after the old one (change last char by +1 in ASCII).

### Android Binary XML (AXML)

- Uses a string pool (chunk type `0x0001`) where strings can be UTF-16LE or UTF-8.
- **Shared entries:** multiple attributes can reference the same string index. This makes it impossible to selectively rename one usage without affecting the other via in-place replacement.
- To selectively rename, you'd need to **add a new string** to the pool and update the attribute's string index — which requires recalculating all pool offsets.

### WhatsApp-Specific Architecture

- Uses **split APKs**: `base.apk` + architecture-specific (`arm64_v8a`) + density-specific (`xhdpi`) splits.
- **Packs native libraries** inside `libs.so` (a compressed container), loaded by a custom `WhatsAppLibLoader`.
- **JNI_OnLoad** in packed libraries calls `FindClass("com/whatsapp/...")` which must match DEX class names.

## Possible Next Steps

1. **ClassLoader hook approach** — Instead of patching native code, hook `ClassLoader` or `Runtime.loadLibrary` to intercept `FindClass` calls and redirect `com/whatsapp/*` → `com/whatsapq/*`. This would be a Java-level hook injected alongside the signature bypass.

2. **Don't rename DEX, only rename manifest** — Keep all Java class names as `com.whatsapp.*` in DEX. Only rename package/permissions/authorities in the manifest. This requires solving the shared-string-pool-entry problem (adding new entries to the AXML string pool).

3. **Unpack → patch → repack `libs.so`** — Reverse-engineer the `WhatsAppLibLoader` packing format, decompress the inner `.so` files, apply the sort-preserving replacement, and recompress. High effort, fragile across WA versions.

4. **JNI bridge** — Create a thin native library that hooks `JNI_OnLoad` and wraps `FindClass` to do the name translation transparently.

**Recommended next step:** Option 1 (ClassLoader hook) — lowest risk, stays in Java/smali land, reuses the existing hook injection infrastructure.

## Files Changed This Session

- `src/omniclone/core/binary_patch.py` — Sort-preserving replacement + DEX patching + `.so` patching + checksum repair
- `src/omniclone/core/adb.py` — `pull_apk_merged()` for split APK merging
- `src/omniclone/cli/main.py` — WhatsApp clone command uses merged APK pull
