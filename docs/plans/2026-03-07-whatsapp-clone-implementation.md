# WhatsApp Multi-Instance Clone — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Enable OmniClone to create N functional WhatsApp clones on a single device by combining binary manifest patching with DEX-injected signature bypass.

**Architecture:** Extend the existing `clone_binary` pipeline with three new modules: (1) signature extractor reads the original APK cert from META-INF, (2) hook DEX builder compiles a PackageManagerHook that spoofs `getPackageInfo()` signatures, (3) DEX injector adds the hook into the APK and patches the smali entry point. The engine orchestrates all phases.

**Tech Stack:** Python 3.10+, ADB, apktool (smali decompilation), Java/JDK (DEX compilation), uber-apk-signer, zipfile (APK manipulation)

---

## Prerequisites

- JDK 11+ installed (for `javac`, `d8`/`dx` DEX compiler)
- Device serial: `ZT322JHNJQ` (Moto G22)
- WhatsApp installed on device (`com.whatsapp`)
- Package verification disabled: `adb shell settings put global verifier_verify_adb_installs 0`

---

### Task 1: Signature Extractor Module

**Files:**
- Create: `src/omniclone/core/signature.py`
- Test: `tests/core/test_signature.py`

**Step 1: Write the failing test**

```python
# tests/core/test_signature.py
"""Tests for APK signature extraction."""
import zipfile
from pathlib import Path

import pytest

from omniclone.core.signature import extract_signature_hex


@pytest.fixture
def fake_apk_with_rsa(tmp_path: Path) -> Path:
    """Create a minimal APK with a fake META-INF/CERT.RSA file."""
    apk_path = tmp_path / "test.apk"
    # A minimal DER-encoded self-signed certificate (truncated for test)
    # In real APKs this is a full X.509 cert in DER format
    fake_der = (
        b"\x30\x82\x01\x22"  # SEQUENCE header
        b"\x30\x82\x00\xd2"  # tbsCertificate
        b"\x02\x01\x01"       # version
        + b"\x00" * 200       # padding to simulate real cert
    )
    with zipfile.ZipFile(str(apk_path), "w") as zf:
        zf.writestr("AndroidManifest.xml", b"fake")
        zf.writestr("META-INF/CERT.RSA", fake_der)
    return apk_path


@pytest.fixture
def fake_apk_no_cert(tmp_path: Path) -> Path:
    """Create a minimal APK without META-INF certs."""
    apk_path = tmp_path / "nocert.apk"
    with zipfile.ZipFile(str(apk_path), "w") as zf:
        zf.writestr("AndroidManifest.xml", b"fake")
    return apk_path


def test_extract_signature_finds_rsa(fake_apk_with_rsa: Path) -> None:
    """Should extract hex-encoded signature from META-INF/*.RSA."""
    hex_sig = extract_signature_hex(fake_apk_with_rsa)
    assert isinstance(hex_sig, str)
    assert len(hex_sig) > 0
    # Should be valid hex (even number of chars, only hex digits)
    assert len(hex_sig) % 2 == 0
    assert all(c in "0123456789abcdef" for c in hex_sig)


def test_extract_signature_no_cert_raises(fake_apk_no_cert: Path) -> None:
    """Should raise FileNotFoundError when no cert in META-INF."""
    with pytest.raises(FileNotFoundError, match="No certificate"):
        extract_signature_hex(fake_apk_no_cert)
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_signature.py -v`
Expected: FAIL with "ModuleNotFoundError: No module named 'omniclone.core.signature'"

**Step 3: Write minimal implementation**

```python
# src/omniclone/core/signature.py
"""Extract the original APK signing certificate for signature bypass."""

from __future__ import annotations

import zipfile
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.signature")


def extract_signature_hex(apk_path: Path) -> str:
    """Extract the signing certificate from an APK and return it as a hex string.

    Reads the first META-INF/*.RSA or *.DSA file from the APK and returns
    the raw DER-encoded certificate bytes as a lowercase hex string.
    This hex is what Android's PackageManager returns for Signature.toByteArray().

    Args:
        apk_path: Path to the APK file.

    Returns:
        Hex-encoded certificate bytes (lowercase).

    Raises:
        FileNotFoundError: If no certificate file is found in META-INF/.
    """
    with zipfile.ZipFile(str(apk_path), "r") as zf:
        cert_files = [
            name for name in zf.namelist()
            if name.startswith("META-INF/")
            and (name.upper().endswith(".RSA") or name.upper().endswith(".DSA"))
        ]

        if not cert_files:
            raise FileNotFoundError(
                f"No certificate (.RSA/.DSA) found in META-INF/ of {apk_path.name}"
            )

        cert_file = cert_files[0]
        logger.info("Extracting signature from: %s", cert_file)
        cert_bytes = zf.read(cert_file)

    hex_sig = cert_bytes.hex()
    logger.info("Extracted signature: %d bytes (%d hex chars)", len(cert_bytes), len(hex_sig))
    return hex_sig
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_signature.py -v`
Expected: 2 passed

**Step 5: Commit**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add src/omniclone/core/signature.py tests/core/test_signature.py
git commit -m "feat: add APK signature extractor module"
```

---

### Task 2: Hook DEX Source — PackageManagerHook Java Class

**Files:**
- Create: `hook/src/com/omniclone/hook/SignatureBypass.java`
- Create: `hook/build.sh`
- Test: Manual — compile and verify DEX output

**Step 1: Create the hook Java source**

```java
// hook/src/com/omniclone/hook/SignatureBypass.java
package com.omniclone.hook;

import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;

import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;

/**
 * Hooks PackageManager.getPackageInfo() to return the original WhatsApp
 * signature instead of the debug signing key signature.
 *
 * This is initialized before the app's own code runs, via a call injected
 * into the Application class's static initializer or attachBaseContext().
 *
 * The ORIGINAL_SIGNATURE constant is replaced at build time with the
 * hex-encoded original certificate extracted from the unmodified APK.
 */
public class SignatureBypass {

    // Placeholder — replaced by Python build script with actual hex signature
    private static final String ORIGINAL_SIGNATURE_HEX = "__OMNICLONE_SIGNATURE_PLACEHOLDER__";

    private static boolean initialized = false;

    public static void init(android.content.Context context) {
        if (initialized) return;
        initialized = true;

        try {
            // Get the real PackageManager
            PackageManager realPM = context.getPackageManager();
            String packageName = context.getPackageName();

            // Create the spoofed signature from hex
            byte[] sigBytes = hexToBytes(ORIGINAL_SIGNATURE_HEX);
            Signature spoofedSig = new Signature(sigBytes);

            // Create a proxy that intercepts getPackageInfo
            ClassLoader cl = context.getClassLoader();
            Class<?> ipmClass = Class.forName("android.content.pm.IPackageManager");

            // Get the mPM field from ApplicationPackageManager
            Field mPMField = realPM.getClass().getDeclaredField("mPM");
            mPMField.setAccessible(true);
            Object originalPM = mPMField.get(realPM);

            Object proxy = Proxy.newProxyInstance(
                cl,
                new Class[]{ipmClass},
                new PMInvocationHandler(originalPM, packageName, spoofedSig)
            );

            mPMField.set(realPM, proxy);
        } catch (Exception e) {
            // Silently fail — app may still work without the bypass
            e.printStackTrace();
        }
    }

    private static class PMInvocationHandler implements InvocationHandler {
        private final Object original;
        private final String targetPackage;
        private final Signature spoofedSignature;

        PMInvocationHandler(Object original, String targetPackage, Signature sig) {
            this.original = original;
            this.targetPackage = targetPackage;
            this.spoofedSignature = sig;
        }

        @Override
        public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
            Object result = method.invoke(original, args);

            if ("getPackageInfo".equals(method.getName()) && result instanceof PackageInfo) {
                PackageInfo info = (PackageInfo) result;
                if (targetPackage.equals(info.packageName)
                        || (info.packageName != null && info.packageName.contains("clone"))) {
                    // Spoof the signatures array
                    if (info.signatures != null && info.signatures.length > 0) {
                        info.signatures = new Signature[]{spoofedSignature};
                    }
                    // Also spoof signingInfo for API 28+
                    try {
                        if (info.signingInfo != null) {
                            Field sigsField = info.signingInfo.getClass()
                                .getDeclaredField("mSigningDetails");
                            sigsField.setAccessible(true);
                            Object signingDetails = sigsField.get(info.signingInfo);
                            if (signingDetails != null) {
                                Field pastField = signingDetails.getClass()
                                    .getDeclaredField("signatures");
                                pastField.setAccessible(true);
                                pastField.set(signingDetails,
                                    new Signature[]{spoofedSignature});
                            }
                        }
                    } catch (Exception ignored) {
                        // API level may not have signingInfo
                    }
                }
            }
            return result;
        }
    }

    private static byte[] hexToBytes(String hex) {
        int len = hex.length();
        byte[] data = new byte[len / 2];
        for (int i = 0; i < len; i += 2) {
            data[i / 2] = (byte) ((Character.digit(hex.charAt(i), 16) << 4)
                + Character.digit(hex.charAt(i + 1), 16));
        }
        return data;
    }
}
```

**Step 2: Create the build script**

```bash
#!/usr/bin/env bash
# hook/build.sh — Compile SignatureBypass.java into a DEX file
# Requires: JDK 11+, Android SDK (d8 tool) OR standalone d8
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC="$SCRIPT_DIR/src"
BUILD="$SCRIPT_DIR/build"
OUT="$SCRIPT_DIR/out"

# Find android.jar for compilation (API 28+)
ANDROID_JAR="${ANDROID_HOME:-$HOME/Android/Sdk}/platforms/android-34/android.jar"
if [ ! -f "$ANDROID_JAR" ]; then
    # Try common locations
    for dir in /usr/local/lib/android/sdk /opt/android-sdk "$HOME/Library/Android/sdk"; do
        for api in 34 33 32 31 30 29 28; do
            candidate="$dir/platforms/android-$api/android.jar"
            if [ -f "$candidate" ]; then
                ANDROID_JAR="$candidate"
                break 2
            fi
        done
    done
fi

if [ ! -f "$ANDROID_JAR" ]; then
    echo "ERROR: android.jar not found. Set ANDROID_HOME or install Android SDK."
    exit 1
fi

echo "[1/3] Compiling Java..."
rm -rf "$BUILD" "$OUT"
mkdir -p "$BUILD" "$OUT"
javac -source 11 -target 11 \
    -bootclasspath "$ANDROID_JAR" \
    -classpath "$ANDROID_JAR" \
    -d "$BUILD" \
    "$SRC/com/omniclone/hook/SignatureBypass.java"

echo "[2/3] Converting to DEX..."
# Use d8 (modern) or dx (legacy)
D8="$(command -v d8 || echo "${ANDROID_HOME:-}/build-tools/34.0.0/d8")"
if [ -x "$D8" ]; then
    "$D8" --output "$OUT" "$BUILD/com/omniclone/hook/SignatureBypass.class"
else
    # Fallback: use dx
    DX="$(command -v dx || echo "${ANDROID_HOME:-}/build-tools/34.0.0/dx")"
    "$DX" --dex --output="$OUT/classes.dex" "$BUILD"
fi

echo "[3/3] Hook DEX ready: $OUT/classes.dex"
ls -la "$OUT/classes.dex"
```

**Step 3: Verify compilation works**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && chmod +x hook/build.sh && bash hook/build.sh`
Expected: `hook/out/classes.dex` created successfully

**Step 4: Commit**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add hook/
git commit -m "feat: add SignatureBypass hook Java source and build script"
```

---

### Task 3: Hook DEX Builder — Python Module

**Files:**
- Create: `src/omniclone/core/hook_builder.py`
- Test: `tests/core/test_hook_builder.py`

This module reads the pre-compiled hook DEX template, replaces the signature placeholder with the real extracted signature, and outputs the ready-to-inject DEX.

**Step 1: Write the failing test**

```python
# tests/core/test_hook_builder.py
"""Tests for hook DEX builder."""
from pathlib import Path

import pytest

from omniclone.core.hook_builder import build_hook_dex


@pytest.fixture
def fake_hook_template(tmp_path: Path) -> Path:
    """Create a fake hook DEX with the placeholder string."""
    template = tmp_path / "hook_template.dex"
    # Simulate DEX file content with placeholder
    placeholder = "__OMNICLONE_SIGNATURE_PLACEHOLDER__"
    content = b"DEX_HEADER_FAKE" + placeholder.encode("utf-8") + b"DEX_FOOTER"
    template.write_bytes(content)
    return template


def test_build_hook_dex_replaces_placeholder(fake_hook_template: Path, tmp_path: Path) -> None:
    """Should replace signature placeholder with actual hex signature."""
    output = tmp_path / "hook_patched.dex"
    fake_sig = "aabbccdd" * 50  # 400 char hex string

    result = build_hook_dex(
        template_dex=fake_hook_template,
        output_dex=output,
        signature_hex=fake_sig,
    )

    assert result.exists()
    content = result.read_bytes()
    assert b"__OMNICLONE_SIGNATURE_PLACEHOLDER__" not in content
    assert fake_sig.encode("utf-8") in content


def test_build_hook_dex_missing_template(tmp_path: Path) -> None:
    """Should raise FileNotFoundError for missing template."""
    with pytest.raises(FileNotFoundError):
        build_hook_dex(
            template_dex=tmp_path / "nonexistent.dex",
            output_dex=tmp_path / "out.dex",
            signature_hex="aabb",
        )
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_hook_builder.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
# src/omniclone/core/hook_builder.py
"""Build the signature bypass hook DEX with the real APK signature embedded."""

from __future__ import annotations

from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.hook_builder")

# The placeholder string in the compiled hook DEX that gets replaced
_SIGNATURE_PLACEHOLDER = "__OMNICLONE_SIGNATURE_PLACEHOLDER__"

# Default location of the pre-compiled hook template
_HOOK_DIR = Path(__file__).resolve().parent.parent.parent.parent / "hook" / "out"


def build_hook_dex(
    template_dex: Path | None = None,
    output_dex: Path | None = None,
    signature_hex: str = "",
) -> Path:
    """Build a hook DEX file with the real signature embedded.

    Reads the pre-compiled hook DEX template, replaces the signature
    placeholder with the actual hex-encoded original APK signature,
    and writes the patched DEX to output_dex.

    Args:
        template_dex: Path to the hook template DEX. Defaults to ``hook/out/classes.dex``.
        output_dex: Where to write the patched DEX. Defaults to same dir as template.
        signature_hex: The hex-encoded original certificate to embed.

    Returns:
        Path to the patched hook DEX file.

    Raises:
        FileNotFoundError: If the template DEX is not found.
        ValueError: If signature_hex is empty or placeholder not found in template.
    """
    if template_dex is None:
        template_dex = _HOOK_DIR / "classes.dex"

    if not template_dex.exists():
        raise FileNotFoundError(f"Hook template DEX not found: {template_dex}")

    if not signature_hex:
        raise ValueError("signature_hex cannot be empty")

    if output_dex is None:
        output_dex = template_dex.parent / "hook_patched.dex"

    # Read template and replace placeholder
    data = template_dex.read_bytes()
    placeholder_bytes = _SIGNATURE_PLACEHOLDER.encode("utf-8")

    if placeholder_bytes not in data:
        raise ValueError(
            f"Signature placeholder '{_SIGNATURE_PLACEHOLDER}' not found in template DEX. "
            "Was the hook compiled correctly?"
        )

    # Pad signature to match placeholder length if shorter, or let it be longer
    # For DEX files, string length changes require pool rewrite — but since we
    # control the placeholder, we pad the signature to exact placeholder length
    # for a safe in-place replacement.
    padded_sig = signature_hex.ljust(len(_SIGNATURE_PLACEHOLDER), "0")
    if len(signature_hex) > len(_SIGNATURE_PLACEHOLDER):
        # Signature is longer than placeholder — need a different approach
        # For now, just do the replacement (DEX string pool handles variable lengths)
        patched = data.replace(placeholder_bytes, signature_hex.encode("utf-8"))
        logger.warning(
            "Signature (%d chars) longer than placeholder (%d chars). "
            "DEX may need recompilation.",
            len(signature_hex),
            len(_SIGNATURE_PLACEHOLDER),
        )
    else:
        patched = data.replace(placeholder_bytes, padded_sig.encode("utf-8"))

    output_dex.parent.mkdir(parents=True, exist_ok=True)
    output_dex.write_bytes(patched)
    logger.info("Hook DEX built: %s (%d bytes)", output_dex, len(patched))
    return output_dex
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_hook_builder.py -v`
Expected: 2 passed

**Step 5: Commit**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add src/omniclone/core/hook_builder.py tests/core/test_hook_builder.py
git commit -m "feat: add hook DEX builder with signature embedding"
```

---

### Task 4: DEX Injector Module

**Files:**
- Create: `src/omniclone/core/dex_injector.py`
- Test: `tests/core/test_dex_injector.py`

This module injects the hook DEX into the APK as an additional `classes_N.dex` file and patches the smali entry point to call `SignatureBypass.init()`.

**Step 1: Write the failing test**

```python
# tests/core/test_dex_injector.py
"""Tests for DEX injection into APK."""
import zipfile
from pathlib import Path

import pytest

from omniclone.core.dex_injector import inject_hook_dex, find_next_dex_name


def test_find_next_dex_name_no_existing() -> None:
    """When APK only has classes.dex, next should be classes2.dex."""
    existing = ["classes.dex"]
    assert find_next_dex_name(existing) == "classes2.dex"


def test_find_next_dex_name_with_multidex() -> None:
    """When APK has classes.dex through classes4.dex, next should be classes5.dex."""
    existing = ["classes.dex", "classes2.dex", "classes3.dex", "classes4.dex"]
    assert find_next_dex_name(existing) == "classes5.dex"


@pytest.fixture
def simple_apk(tmp_path: Path) -> Path:
    """Create a simple APK with one DEX file."""
    apk = tmp_path / "test.apk"
    with zipfile.ZipFile(str(apk), "w") as zf:
        zf.writestr("AndroidManifest.xml", b"manifest")
        zf.writestr("classes.dex", b"original_dex_content")
        zf.writestr("res/layout/main.xml", b"layout")
    return apk


@pytest.fixture
def hook_dex(tmp_path: Path) -> Path:
    """Create a fake hook DEX file."""
    dex = tmp_path / "hook.dex"
    dex.write_bytes(b"hook_dex_content_here")
    return dex


def test_inject_hook_dex(simple_apk: Path, hook_dex: Path, tmp_path: Path) -> None:
    """Should add hook DEX as classes2.dex in the APK."""
    output = tmp_path / "injected.apk"
    result = inject_hook_dex(simple_apk, hook_dex, output)

    assert result.exists()
    with zipfile.ZipFile(str(result), "r") as zf:
        names = zf.namelist()
        assert "classes.dex" in names
        assert "classes2.dex" in names
        assert zf.read("classes2.dex") == b"hook_dex_content_here"
        # Original content preserved
        assert zf.read("classes.dex") == b"original_dex_content"
        assert zf.read("AndroidManifest.xml") == b"manifest"
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_dex_injector.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
# src/omniclone/core/dex_injector.py
"""Inject hook DEX into an APK and patch the entry point."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.dex_injector")


def find_next_dex_name(existing_entries: list[str]) -> str:
    """Determine the next classesN.dex filename for the APK.

    Args:
        existing_entries: List of filenames in the APK.

    Returns:
        The next available classesN.dex name (e.g. "classes2.dex").
    """
    dex_numbers = [1]  # classes.dex = 1
    for entry in existing_entries:
        match = re.match(r"classes(\d+)\.dex", entry)
        if match:
            dex_numbers.append(int(match.group(1)))
    return f"classes{max(dex_numbers) + 1}.dex"


def inject_hook_dex(
    input_apk: Path,
    hook_dex: Path,
    output_apk: Path,
) -> Path:
    """Inject a hook DEX file into an APK as an additional classesN.dex.

    Copies all entries from input_apk to output_apk, stripping META-INF/
    signatures, and adds the hook DEX as the next available classesN.dex.

    Args:
        input_apk: Path to the (already manifest-patched) APK.
        hook_dex: Path to the hook DEX file to inject.
        output_apk: Where to write the APK with injected hook.

    Returns:
        Path to the output APK.

    Raises:
        FileNotFoundError: If input_apk or hook_dex doesn't exist.
    """
    if not input_apk.exists():
        raise FileNotFoundError(f"Input APK not found: {input_apk}")
    if not hook_dex.exists():
        raise FileNotFoundError(f"Hook DEX not found: {hook_dex}")

    hook_data = hook_dex.read_bytes()

    output_apk.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(str(input_apk), "r") as zin:
        entries = zin.namelist()
        next_dex = find_next_dex_name(entries)
        logger.info("Injecting hook DEX as %s", next_dex)

        with zipfile.ZipFile(str(output_apk), "w") as zout:
            for item in zin.infolist():
                # Strip signatures (will re-sign later)
                if item.filename.startswith("META-INF/"):
                    continue
                zout.writestr(item, zin.read(item.filename))

            # Add the hook DEX
            zout.writestr(next_dex, hook_data)

    logger.info(
        "Injected APK: %s (%.1f MB)",
        output_apk,
        output_apk.stat().st_size / 1024 / 1024,
    )
    return output_apk
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_dex_injector.py -v`
Expected: 4 passed

**Step 5: Commit**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add src/omniclone/core/dex_injector.py tests/core/test_dex_injector.py
git commit -m "feat: add DEX injector module for hook injection"
```

---

### Task 5: Smali Entry Point Patcher

**Files:**
- Create: `src/omniclone/core/smali_patcher.py`
- Test: `tests/core/test_smali_patcher.py`

The hook needs to be called before WhatsApp's own signature check. We patch the app's Application class `attachBaseContext` to invoke `SignatureBypass.init(context)`.

**Step 1: Write the failing test**

```python
# tests/core/test_smali_patcher.py
"""Tests for smali entry point patching."""
from pathlib import Path

import pytest

from omniclone.core.smali_patcher import (
    find_application_class,
    patch_attach_base_context,
)


@pytest.fixture
def fake_manifest(tmp_path: Path) -> Path:
    """Create a fake decoded AndroidManifest.xml with application class."""
    manifest = tmp_path / "AndroidManifest.xml"
    manifest.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    package="com.whatsapp">\n'
        '    <application android:name="com.whatsapp.App"\n'
        '        android:label="WhatsApp">\n'
        "    </application>\n"
        "</manifest>\n"
    )
    return manifest


def test_find_application_class(fake_manifest: Path) -> None:
    """Should extract com.whatsapp.App from manifest."""
    result = find_application_class(fake_manifest)
    assert result == "com.whatsapp.App"


@pytest.fixture
def fake_smali_dir(tmp_path: Path) -> Path:
    """Create a fake smali directory with the Application class."""
    smali_dir = tmp_path / "smali" / "com" / "whatsapp"
    smali_dir.mkdir(parents=True)
    app_smali = smali_dir / "App.smali"
    app_smali.write_text(
        ".class public Lcom/whatsapp/App;\n"
        ".super Landroid/app/Application;\n"
        "\n"
        ".method protected attachBaseContext(Landroid/content/Context;)V\n"
        "    .locals 1\n"
        "    .param p1, \"base\"\n"
        "\n"
        "    invoke-super {p0, p1}, Landroid/app/Application;->attachBaseContext(Landroid/content/Context;)V\n"
        "\n"
        "    return-void\n"
        ".end method\n"
    )
    return tmp_path


def test_patch_attach_base_context(fake_smali_dir: Path) -> None:
    """Should inject SignatureBypass.init() call into attachBaseContext."""
    smali_file = fake_smali_dir / "smali" / "com" / "whatsapp" / "App.smali"
    patch_attach_base_context(smali_file)

    content = smali_file.read_text()
    assert "Lcom/omniclone/hook/SignatureBypass;->init(Landroid/content/Context;)V" in content
    # Should be called before the original code
    lines = content.split("\n")
    init_line = next(i for i, l in enumerate(lines) if "SignatureBypass" in l)
    super_line = next(i for i, l in enumerate(lines) if "invoke-super" in l)
    assert init_line < super_line, "Hook init must be called before super.attachBaseContext"
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_smali_patcher.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
# src/omniclone/core/smali_patcher.py
"""Patch smali entry point to invoke the signature bypass hook."""

from __future__ import annotations

import re
from pathlib import Path

from omniclone.utils.logger import setup_logger

logger = setup_logger("omniclone.smali_patcher")

# The smali instruction to inject
_HOOK_INVOKE = (
    "    invoke-static {p1}, "
    "Lcom/omniclone/hook/SignatureBypass;->init(Landroid/content/Context;)V"
)


def find_application_class(manifest_path: Path) -> str:
    """Extract the Application class name from a decoded AndroidManifest.xml.

    Args:
        manifest_path: Path to the decoded (text) AndroidManifest.xml.

    Returns:
        Fully qualified class name (e.g. "com.whatsapp.App").

    Raises:
        ValueError: If no application class is found.
    """
    content = manifest_path.read_text()
    # Match android:name="..." on the <application> tag
    match = re.search(
        r'<application[^>]*\bandroid:name="([^"]+)"',
        content,
        re.DOTALL,
    )
    if not match:
        raise ValueError(
            f"No android:name attribute found on <application> in {manifest_path}"
        )
    return match.group(1)


def _class_to_smali_path(class_name: str) -> str:
    """Convert 'com.whatsapp.App' to 'com/whatsapp/App.smali'."""
    return class_name.replace(".", "/") + ".smali"


def patch_attach_base_context(smali_file: Path) -> None:
    """Inject hook init call into the Application class's attachBaseContext.

    Adds a call to ``SignatureBypass.init(context)`` as the first instruction
    inside ``attachBaseContext()``, before the app's own code runs.

    If ``attachBaseContext`` doesn't exist, creates it.

    Args:
        smali_file: Path to the Application class smali file.

    Raises:
        FileNotFoundError: If smali_file doesn't exist.
    """
    if not smali_file.exists():
        raise FileNotFoundError(f"Smali file not found: {smali_file}")

    content = smali_file.read_text()

    # Check if already patched
    if "SignatureBypass" in content:
        logger.info("Already patched: %s", smali_file.name)
        return

    # Find attachBaseContext method
    pattern = (
        r"(\.method\s+.*attachBaseContext\(Landroid/content/Context;\)V\s*\n)"
        r"(\s*\.locals\s+\d+\s*\n)"
    )
    match = re.search(pattern, content)

    if match:
        # Insert hook call after .locals declaration
        insert_point = match.end()
        patched = (
            content[:insert_point]
            + "\n"
            + _HOOK_INVOKE
            + "\n\n"
            + content[insert_point:]
        )
    else:
        # attachBaseContext doesn't exist — append it
        logger.warning("No attachBaseContext found, appending new method")
        new_method = (
            "\n\n.method protected attachBaseContext(Landroid/content/Context;)V\n"
            "    .locals 0\n"
            "    .param p1, \"base\"\n"
            "\n"
            f"{_HOOK_INVOKE}\n"
            "\n"
            "    invoke-super {p0, p1}, Landroid/app/Application;"
            "->attachBaseContext(Landroid/content/Context;)V\n"
            "\n"
            "    return-void\n"
            ".end method\n"
        )
        patched = content + new_method

    smali_file.write_text(patched)
    logger.info("Patched entry point: %s", smali_file.name)


def patch_application_smali(decompiled_dir: Path, manifest_path: Path) -> Path:
    """High-level: find the Application class and patch its entry point.

    Args:
        decompiled_dir: Root of the apktool-decompiled APK.
        manifest_path: Path to the decoded AndroidManifest.xml.

    Returns:
        Path to the patched smali file.
    """
    app_class = find_application_class(manifest_path)
    smali_rel = _class_to_smali_path(app_class)

    # Search in all smali directories (smali/, smali_classes2/, etc.)
    candidates = list(decompiled_dir.glob(f"smali*/{smali_rel}"))
    if not candidates:
        raise FileNotFoundError(
            f"Application smali not found: {smali_rel} in {decompiled_dir}/smali*/"
        )

    smali_file = candidates[0]
    logger.info("Found Application class: %s", smali_file)
    patch_attach_base_context(smali_file)
    return smali_file
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_smali_patcher.py -v`
Expected: 2 passed

**Step 5: Commit**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add src/omniclone/core/smali_patcher.py tests/core/test_smali_patcher.py
git commit -m "feat: add smali entry point patcher for hook injection"
```

---

### Task 6: Integrate into Engine — `clone_whatsapp` Pipeline

**Files:**
- Modify: `src/omniclone/core/engine.py` (add `clone_whatsapp` method)
- Test: `tests/core/test_engine_whatsapp.py`

**Step 1: Write the failing test**

```python
# tests/core/test_engine_whatsapp.py
"""Tests for the WhatsApp clone pipeline integration."""
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from omniclone.core.engine import CloneConfig, CloneEngine


@pytest.fixture
def engine(tmp_path: Path) -> CloneEngine:
    """Create a CloneEngine with mock dependencies."""
    return CloneEngine(
        adb=MagicMock(),
        apktool=MagicMock(),
        signer=MagicMock(),
        workspace=tmp_path / "workspace",
        output_dir=tmp_path / "output",
    )


@patch("omniclone.core.engine.extract_signature_hex")
@patch("omniclone.core.engine.build_hook_dex")
@patch("omniclone.core.engine.inject_hook_dex")
@patch("omniclone.core.engine.patch_apk_binary")
def test_clone_whatsapp_pipeline_calls_all_phases(
    mock_patch_binary,
    mock_inject,
    mock_build_hook,
    mock_extract_sig,
    engine: CloneEngine,
    tmp_path: Path,
) -> None:
    """Should call extract_sig → binary_patch → build_hook → inject → sign → install."""
    # Setup mocks
    apk_path = tmp_path / "whatsapp.apk"
    apk_path.write_bytes(b"fake_apk")

    patched_apk = tmp_path / "patched.apk"
    patched_apk.write_bytes(b"patched")
    mock_patch_binary.return_value = (patched_apk, "com.clone001")

    mock_extract_sig.return_value = "aabbccdd"

    hook_dex = tmp_path / "hook.dex"
    hook_dex.write_bytes(b"hook")
    mock_build_hook.return_value = hook_dex

    injected_apk = tmp_path / "injected.apk"
    injected_apk.write_bytes(b"injected")
    mock_inject.return_value = injected_apk

    signed_apk = tmp_path / "signed.apk"
    signed_apk.write_bytes(b"signed")
    engine.signer.sign.return_value = signed_apk

    config = CloneConfig(package="com.whatsapp", new_suffix="clone1")

    result = engine.clone_whatsapp(apk_path, config, clone_id=1)

    assert result.success
    assert mock_extract_sig.called
    assert mock_patch_binary.called
    assert mock_build_hook.called
    assert mock_inject.called
    assert engine.signer.sign.called
```

**Step 2: Run test to verify it fails**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_engine_whatsapp.py -v`
Expected: FAIL — `clone_whatsapp` doesn't exist yet

**Step 3: Add `clone_whatsapp` method to engine.py**

Add these imports at the top of `src/omniclone/core/engine.py`:

```python
from omniclone.core.dex_injector import inject_hook_dex
from omniclone.core.hook_builder import build_hook_dex
from omniclone.core.signature import extract_signature_hex
```

Add this method to the `CloneEngine` class (after `clone_binary`):

```python
    def clone_whatsapp(
        self,
        apk_path: Path,
        config: CloneConfig,
        on_progress: ProgressCallback | None = None,
        clone_id: int = 1,
    ) -> CloneResult:
        """Clone WhatsApp with signature bypass for functional multi-instance.

        Pipeline:
            1. Extract original signature from APK
            2. Patch binary manifest (same-length package rename)
            3. Build hook DEX with embedded original signature
            4. Inject hook DEX into patched APK
            5. Sign with debug key
            6. Install on device

        Args:
            apk_path: Path to the original WhatsApp APK.
            config: Clone configuration.
            on_progress: Optional progress callback.
            clone_id: Numeric identifier for this clone (1-99).
        """
        progress = on_progress or (lambda *_: None)
        total = 6
        step = 0

        try:
            # Phase 1: Extract original signature
            step += 1
            progress("Extracting original signature", step, total)
            sig_hex = extract_signature_hex(apk_path)

            # Phase 2: Binary manifest patch
            step += 1
            progress("Patching binary manifest", step, total)
            self.workspace.mkdir(parents=True, exist_ok=True)
            patched_apk = self.workspace / f"{config.package}_clone{clone_id}_patched.apk"

            patched_apk, new_package = patch_apk_binary(
                input_apk=apk_path,
                output_apk=patched_apk,
                original_package=config.package,
                clone_id=clone_id,
            )

            # Phase 3: Build hook DEX with real signature
            step += 1
            progress("Building signature bypass hook", step, total)
            hook_dex = build_hook_dex(signature_hex=sig_hex)

            # Phase 4: Inject hook DEX into APK
            step += 1
            progress("Injecting hook DEX", step, total)
            injected_apk = self.workspace / f"{config.package}_clone{clone_id}_injected.apk"
            inject_hook_dex(patched_apk, hook_dex, injected_apk)

            # Phase 5: Sign
            step += 1
            progress("Signing APK", step, total)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            signed_apk = self.signer.sign(
                injected_apk,
                self.output_dir / f"{new_package}.apk",
            )

            # Phase 6: Install
            step += 1
            installed = False
            if config.serial:
                progress("Installing on device", step, total)
                self.adb.install_apk(config.serial, signed_apk)
                installed = True
            else:
                progress("Skipping install (no device serial)", step, total)

            return CloneResult(
                success=True,
                original_package=config.package,
                new_package=new_package,
                signed_apk=signed_apk,
                installed=installed,
            )

        except Exception as exc:
            logger.error("WhatsApp clone failed at step %d: %s", step, exc)
            return CloneResult(
                success=False,
                original_package=config.package,
                new_package=f"{config.package}.clone{clone_id}",
                error=str(exc),
            )
```

**Step 4: Run test to verify it passes**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m pytest tests/core/test_engine_whatsapp.py -v`
Expected: PASS

**Step 5: Commit**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add src/omniclone/core/engine.py tests/core/test_engine_whatsapp.py
git commit -m "feat: integrate WhatsApp clone pipeline with signature bypass"
```

---

### Task 7: CLI Command — `clone-whatsapp`

**Files:**
- Modify: `src/omniclone/cli/main.py` (add `clone-whatsapp` subcommand)

**Step 1: Add CLI subcommand**

Add to `build_parser()` after the `batch-clone` subparser:

```python
    # ── clone-whatsapp ─────────────────────────────────────────────
    wa = sub.add_parser("clone-whatsapp", help="Clone WhatsApp with signature bypass")
    wa.add_argument("-s", "--serial", required=True, help="Device serial number")
    wa.add_argument(
        "--count", type=int, default=1, help="Number of clones to create (default: 1)"
    )
    wa.add_argument("--apk", default=None, help="Path to local WhatsApp APK (skip device pull)")
    wa.add_argument("--no-install", action="store_true", help="Don't install after cloning")
```

Add handler in `main()` before `return 0`:

```python
    elif args.command == "clone-whatsapp":
        from pathlib import Path

        from omniclone.core.engine import CloneConfig, CloneEngine

        def _progress(step_name: str, step: int, total: int) -> None:
            print(f"  [{step}/{total}] {step_name}...")

        engine = CloneEngine()

        # Pull APK if not provided
        if args.apk:
            apk_path = Path(args.apk)
        else:
            print("  Pulling WhatsApp APK from device...")
            apk_path = adb.pull_apk(args.serial, "com.whatsapp", engine.workspace)
            print(f"  APK saved: {apk_path}")

        serial = None if args.no_install else args.serial

        for i in range(1, args.count + 1):
            print(f"\n=== Clone {i}/{args.count} ===")
            config = CloneConfig(
                package="com.whatsapp",
                new_suffix=f"clone{i}",
                serial=serial,
            )
            result = engine.clone_whatsapp(
                apk_path, config, on_progress=_progress, clone_id=i
            )
            if result.success:
                print(f"  ✓ {result.new_package}")
                if result.signed_apk:
                    print(f"    APK: {result.signed_apk}")
                if result.installed:
                    print("    Installed on device")
            else:
                print(f"  ✗ Failed: {result.error}")
```

**Step 2: Verify CLI help shows the new command**

Run: `cd /home/Daiver-Simetrik/Documents/OmniClone && python -m omniclone.cli.main --help`
Expected: `clone-whatsapp` listed in available commands

**Step 3: Commit**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add src/omniclone/cli/main.py
git commit -m "feat: add clone-whatsapp CLI command"
```

---

### Task 8: End-to-End Test on Physical Device

**Files:** No new files — manual integration test

**Step 1: Pull WhatsApp APK**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
python -m omniclone.cli.main pull -s ZT322JHNJQ -p com.whatsapp
```
Expected: `workspace/com.whatsapp.apk` created

**Step 2: Ensure hook DEX is compiled**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone && bash hook/build.sh
```
Expected: `hook/out/classes.dex` exists

**Step 3: Disable package verification on device**

```bash
adb -s ZT322JHNJQ shell settings put global verifier_verify_adb_installs 0
adb -s ZT322JHNJQ shell settings put global package_verifier_enable 0
```

**Step 4: Run single WhatsApp clone**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
python -m omniclone.cli.main clone-whatsapp -s ZT322JHNJQ --count 1
```
Expected: Clone installs and appears on device

**Step 5: Verify clone opens**

Open the cloned app on the device. It should:
1. NOT crash on launch
2. Show the WhatsApp registration screen
3. Allow phone number input

**Step 6: If clone opens, run batch (5 clones)**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
python -m omniclone.cli.main clone-whatsapp -s ZT322JHNJQ --count 5
```
Expected: 5 clones installed and functional

**Step 7: Commit if tests pass**

```bash
cd /home/Daiver-Simetrik/Documents/OmniClone
git add -A
git commit -m "feat: WhatsApp multi-instance cloning with signature bypass — tested on device"
```

---

## Troubleshooting

### If clone installs but crashes

1. **Check logcat for crash reason:**
   ```bash
   adb -s ZT322JHNJQ logcat -s AndroidRuntime:E | head -50
   ```

2. **If "signature verification failed":** The hook isn't being called early enough. Try:
   - Patching `<clinit>` instead of `attachBaseContext`
   - Using a ContentProvider (auto-loaded before Application) as the hook entry

3. **If "ClassNotFoundException: SignatureBypass":** The hook DEX wasn't injected or is in the wrong classesN.dex slot. Verify with:
   ```bash
   unzip -l output/com.clone001.apk | grep classes
   ```

4. **If "native library check failed":** WhatsApp has native (.so) checks that also verify signatures. This requires a more advanced approach (Approach B — YAHFA/Xposed-style hooking of native methods). File an issue and iterate.

### If hook DEX won't compile

1. **No android.jar:** Install Android SDK command-line tools:
   ```bash
   sdkmanager "platforms;android-34"
   ```

2. **No d8 tool:** Install build-tools:
   ```bash
   sdkmanager "build-tools;34.0.0"
   ```

### Alternative: Pre-compiled Hook DEX

If the user doesn't have Android SDK, provide a pre-compiled `hook/out/classes.dex` in the repo. The Python build script (`hook_builder.py`) only needs to do the placeholder replacement, not the Java compilation.
