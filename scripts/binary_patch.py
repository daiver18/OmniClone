"""
Direct binary approach: modify the APK's AndroidManifest.xml binary
by rewriting the string pool with modified strings, then repackage.
"""
import zipfile
import struct
import io
import shutil
import tempfile
from pathlib import Path


def read_utf16_string(data: bytes, offset: int) -> tuple[str, int]:
    """Read a UTF-16 encoded string from AXML string pool."""
    char_len = struct.unpack_from('<H', data, offset)[0]
    pos = offset + 2
    if char_len & 0x8000:
        char_len = ((char_len & 0x7FFF) << 16) | struct.unpack_from('<H', data, pos)[0]
        pos += 2
    s = data[pos:pos + char_len * 2].decode('utf-16-le', errors='replace')
    return s, pos + char_len * 2 + 2  # +2 for null terminator


def write_utf16_string(s: str) -> bytes:
    """Write a UTF-16 encoded string for AXML string pool."""
    encoded = s.encode('utf-16-le')
    char_len = len(s)
    if char_len > 0x7FFF:
        header = struct.pack('<HH', (char_len >> 16) | 0x8000, char_len & 0xFFFF)
    else:
        header = struct.pack('<H', char_len)
    return header + encoded + b'\x00\x00'  # null terminator


def read_utf8_string(data: bytes, offset: int) -> tuple[str, int]:
    """Read a UTF-8 encoded string from AXML string pool."""
    pos = offset
    char_len = data[pos]
    pos += 1
    if char_len & 0x80:
        char_len = ((char_len & 0x7F) << 8) | data[pos]
        pos += 1
    byte_len = data[pos]
    pos += 1
    if byte_len & 0x80:
        byte_len = ((byte_len & 0x7F) << 8) | data[pos]
        pos += 1
    s = data[pos:pos + byte_len].decode('utf-8', errors='replace')
    return s, pos + byte_len + 1  # +1 for null terminator


def write_utf8_string(s: str) -> bytes:
    """Write a UTF-8 encoded string for AXML string pool."""
    encoded = s.encode('utf-8')
    char_len = len(s)
    byte_len = len(encoded)

    result = bytearray()
    if char_len > 0x7F:
        result.append((char_len >> 8) | 0x80)
        result.append(char_len & 0xFF)
    else:
        result.append(char_len)

    if byte_len > 0x7F:
        result.append((byte_len >> 8) | 0x80)
        result.append(byte_len & 0xFF)
    else:
        result.append(byte_len)

    result.extend(encoded)
    result.append(0)  # null terminator
    return bytes(result)


def patch_manifest(manifest: bytes, old_pkg: str, new_pkg: str) -> bytes:
    """Patch the binary AndroidManifest.xml by rewriting the string pool."""

    # Parse header
    magic = struct.unpack_from('<H', manifest, 0)[0]
    assert magic == 0x0003, f"Not an AXML file: 0x{magic:04x}"

    # String pool chunk
    sp_type = struct.unpack_from('<H', manifest, 8)[0]
    sp_header_size = struct.unpack_from('<H', manifest, 10)[0]
    sp_size = struct.unpack_from('<I', manifest, 12)[0]
    string_count = struct.unpack_from('<I', manifest, 16)[0]
    style_count = struct.unpack_from('<I', manifest, 20)[0]
    flags = struct.unpack_from('<I', manifest, 24)[0]
    strings_start = struct.unpack_from('<I', manifest, 28)[0]
    styles_start = struct.unpack_from('<I', manifest, 32)[0]

    is_utf8 = bool(flags & (1 << 8))
    print(f"  StringPool: {string_count} strings, UTF8={is_utf8}")

    # Read string offsets
    offsets_start = 8 + sp_header_size
    offsets = []
    for i in range(string_count):
        off = struct.unpack_from('<I', manifest, offsets_start + i * 4)[0]
        offsets.append(off)

    # Read all strings
    data_start = 8 + strings_start
    strings = []
    for i in range(string_count):
        abs_pos = data_start + offsets[i]
        if is_utf8:
            s, _ = read_utf8_string(manifest, abs_pos)
        else:
            s, _ = read_utf16_string(manifest, abs_pos)
        strings.append(s)

    # Apply replacements
    replacements = 0
    new_strings = []
    for s in strings:
        new_s = s
        if old_pkg in s:
            new_s = s.replace(old_pkg, new_pkg)
        elif s.startswith("com.instagram.") and "clone" not in s:
            new_s = s.replace("com.instagram.", "com.instagram.clone1.")

        if new_s != s:
            replacements += 1
        new_strings.append(new_s)

    print(f"  Replaced {replacements} strings")

    # Rebuild string data
    if is_utf8:
        write_fn = write_utf8_string
    else:
        write_fn = write_utf16_string

    new_string_data = bytearray()
    new_offsets = []
    for s in new_strings:
        new_offsets.append(len(new_string_data))
        new_string_data.extend(write_fn(s))

    # Rebuild styles if present (copy as-is from original)
    old_string_data_start = data_start
    old_sp_end = 8 + sp_size
    if style_count > 0 and styles_start > 0:
        old_styles_abs = 8 + styles_start
        style_data = manifest[old_styles_abs:old_sp_end]
    else:
        style_data = b''

    # Build new string pool
    new_sp_header_size = sp_header_size  # keep same
    new_offsets_data = b''.join(struct.pack('<I', off) for off in new_offsets)

    # Style offsets (copy from original)
    if style_count > 0:
        style_offsets_start = offsets_start + string_count * 4
        style_offsets_data = manifest[style_offsets_start:style_offsets_start + style_count * 4]
    else:
        style_offsets_data = b''

    # Calculate new strings_start
    new_strings_start = new_sp_header_size + len(new_offsets_data) + len(style_offsets_data)
    # Align to 4 bytes
    padding_before_strings = (4 - (new_strings_start % 4)) % 4

    new_strings_start_aligned = new_strings_start + padding_before_strings

    # Calculate new styles_start
    if style_count > 0:
        new_styles_start = new_strings_start_aligned + len(new_string_data)
        padding_before_styles = (4 - (new_styles_start % 4)) % 4
        new_styles_start += padding_before_styles
    else:
        new_styles_start = 0

    # Build the new StringPool chunk (without the chunk header type+size at offset 8)
    new_sp_body = bytearray()
    new_sp_body.extend(struct.pack('<I', string_count))
    new_sp_body.extend(struct.pack('<I', style_count))
    new_sp_body.extend(struct.pack('<I', flags))
    new_sp_body.extend(struct.pack('<I', new_strings_start_aligned))
    new_sp_body.extend(struct.pack('<I', new_styles_start))
    new_sp_body.extend(new_offsets_data)
    new_sp_body.extend(style_offsets_data)
    new_sp_body.extend(b'\x00' * padding_before_strings)
    new_sp_body.extend(new_string_data)
    if style_count > 0:
        if padding_before_styles:
            new_sp_body.extend(b'\x00' * padding_before_styles)
        new_sp_body.extend(style_data)

    new_sp_size = 8 + len(new_sp_body)  # 8 = type(2) + headerSize(2) + size(4)

    # Build new StringPool chunk header
    new_sp_chunk = bytearray()
    new_sp_chunk.extend(struct.pack('<H', sp_type))
    new_sp_chunk.extend(struct.pack('<H', 28))  # header size is always 28
    new_sp_chunk.extend(struct.pack('<I', new_sp_size))
    new_sp_chunk.extend(new_sp_body)

    # Rest of the manifest (everything after the string pool)
    rest = manifest[old_sp_end:]

    # Build complete AXML
    new_manifest = bytearray()
    # File header (before string pool): type(2) + headerSize(2) + totalSize(4)
    file_header = manifest[:8]
    new_total = 8 + len(new_sp_chunk) + len(rest)
    new_manifest.extend(struct.pack('<H', magic))
    new_manifest.extend(struct.pack('<H', struct.unpack_from('<H', manifest, 2)[0]))
    new_manifest.extend(struct.pack('<I', new_total))
    new_manifest.extend(new_sp_chunk)
    new_manifest.extend(rest)

    print(f"  New manifest size: {len(new_manifest)} (was {len(manifest)})")
    return bytes(new_manifest)


def clone_apk(
    input_apk: Path,
    output_apk: Path,
    old_pkg: str = "com.instagram.android",
    new_pkg: str = "com.instagram.android.clone1",
) -> Path:
    """Clone an APK by patching its binary manifest directly."""

    print(f"[1/3] Reading {input_apk.name}...")
    with zipfile.ZipFile(str(input_apk), 'r') as zin:
        manifest = zin.read("AndroidManifest.xml")
        all_entries = zin.namelist()

    print(f"[2/3] Patching manifest ({len(manifest)} bytes)...")
    new_manifest = patch_manifest(manifest, old_pkg, new_pkg)

    print(f"[3/3] Rebuilding APK ({len(all_entries)} entries)...")
    with zipfile.ZipFile(str(input_apk), 'r') as zin:
        with zipfile.ZipFile(str(output_apk), 'w') as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "AndroidManifest.xml":
                    data = new_manifest
                # Remove signature files (will re-sign later)
                if item.filename.startswith("META-INF/"):
                    continue
                zout.writestr(item, data)

    print(f"  Output: {output_apk} ({output_apk.stat().st_size / 1024 / 1024:.1f} MB)")
    return output_apk


if __name__ == "__main__":
    input_apk = Path("workspace/com.instagram.android.apk")
    output_apk = Path("workspace/ig_clone_binary.apk")

    clone_apk(input_apk, output_apk)
    print("\n=== DONE ===")
