# WhatsApp Multi-Instance Clone — Design Document

**Date:** 2026-03-07
**Goal:** Create N functional WhatsApp clones on a single physical device via USB/ADB.
**Target:** 5-10 simultaneous instances, no root required.

## Problem

Our current binary manifest patching (Fase 1) successfully installs cloned APKs but they crash at launch because apps like WhatsApp and Instagram perform runtime signature verification — the app checks its own certificate via `PackageManager.getPackageInfo()` and detects that it was re-signed.

## Solution: DEX-Level Signature Bypass + Package Rename

Combine our existing binary manifest patcher with a DEX-injected hook that spoofs the APK signature at runtime. This is the same approach used by WhatsApp mods (GBWhatsApp, FMWhatsApp) and validated by the open-source [WhatsAppPatcher](https://github.com/Schwartzblat/WhatsAppPatcher).

## Architecture

```
OmniClone Desktop (Python)
│
├── Phase 1: Extract
│   ├── Pull APK from device via ADB (split APK support)
│   └── Extract original signature from META-INF/*.RSA|DSA
│
├── Phase 2: Patch Manifest (binary in-place)
│   ├── Same-length string replacement in UTF-16LE string pool
│   ├── Changes package name + all provider authorities
│   └── "whatsapp" (8 chars) → "cloneN01" (8 chars) for clone N
│
├── Phase 3: Inject Signature Bypass (NEW)
│   ├── Add hook DEX (classes_hook.dex) into APK
│   ├── Hook patches PackageManager.getPackageInfo()
│   ├── Returns spoofed original signature to bypass verification
│   └── Patch smali entry point to invoke hook on app load
│
├── Phase 4: Sign & Install
│   ├── Re-sign with debug key (hook makes app trust it)
│   └── Install via ADB alongside original
│
└── Repeat for N clones with different package names
```

## Phase 3 Detail: Signature Bypass Hook

### What Gets Hooked

The hook intercepts `android.content.pm.PackageManager.getPackageInfo()` (all overloads) and replaces the `signatures` array in the returned `PackageInfo` with the original WhatsApp signature extracted in Phase 1.

### How It's Injected

Two approaches (we'll start with the simpler one):

**Approach A — Pre-compiled hook DEX (recommended for MVP):**
1. Build a standalone `hook.dex` containing the `PackageManagerHook` class
2. The hook class uses reflection to intercept `getPackageInfo()` calls
3. Inject hook.dex as an additional DEX file (classes_N.dex) in the APK
4. Patch the app's main Application class smali to call the hook's init method

**Approach B — YAHFA runtime hooking framework (WhatsAppPatcher approach):**
1. Use the YAHFA framework for method-level hooking at runtime
2. More powerful but adds significant complexity and dependency on native code
3. Better for production; overkill for MVP

### Signature Extraction

```python
# Extract from META-INF/*.RSA or *.DSA in original APK
# Convert DER certificate to Android Signature hex format
# Embed as constant in hook DEX
```

### Entry Point Patching

The hook must be initialized before WhatsApp's own signature check runs. We patch the `<clinit>` (static initializer) or `attachBaseContext()` of the main Application class to call our hook:

```smali
invoke-static {}, Lcom/omniclone/hook/SignatureBypass;->init()V
```

## Package Naming Strategy

| Clone # | Package Name | Segment Replacement |
|---------|-------------|-------------------|
| Original | com.whatsapp | — |
| Clone 1 | com.clone001 | whatsapp → clone001 |
| Clone 2 | com.clone002 | whatsapp → clone002 |
| Clone N | com.clone00N | whatsapp → clone00N |

Note: "whatsapp" is 8 chars, "clone00N" is 8 chars. Same-length replacement keeps binary manifest valid.

## Key Dependencies

- **apktool** — decompile smali for entry point patching (Phase 3 only, not for resources)
- **uber-apk-signer** — re-signing
- **Java/JDK** — compile hook DEX
- **ADB** — device communication

## Risks & Mitigations

| Risk | Mitigation |
|------|-----------|
| WhatsApp updates break hook | Pin to known working version; hook targets stable Android API |
| Server-side ban for modified client | Out of scope — inherent risk of any mod approach |
| Native code checks beyond Java | Start with Java-level bypass; add native hooks if needed |
| Split APK complexity | Already handled by our ADB wrapper |

## Success Criteria

1. Clone installs alongside original WhatsApp
2. Clone opens without crashing
3. Clone can register/verify a phone number
4. Multiple clones (N=5) coexist on same device
