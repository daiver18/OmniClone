# OmniClone 📱

**Extract, batch clone & install Android apps via USB — no bloatware needed.**

OmniClone is an open-source desktop tool (Windows/Linux) that lets you extract APKs from your Android device, clone them with different package names, and install multiple copies — all through a USB connection using ADB.

## Features (Roadmap)

- **APK Extraction** — Pull any installed app from your device via ADB
- **Batch Cloning** — Create multiple copies of an app with unique package names
- **Manifest Editing** — Automatic package name, providers & label modification
- **One-click Install** — Push cloned APKs back to the device
- **Desktop GUI** — Clean dark-mode interface built with CustomTkinter
- **No Mobile App Required** — Everything runs from your computer

## Quick Start

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (package manager)
- [ADB](https://developer.android.com/tools/adb) (Android SDK Platform-Tools)
- [Apktool](https://apktool.org/) (for decompiling/recompiling)
- Java Runtime (for APK signing)

### Installation

```bash
# Clone the repo
git clone https://github.com/YOUR_USER/OmniClone.git
cd OmniClone

# Install dependencies
uv sync

# Install dev dependencies
uv sync --extra dev

# Set up pre-commit hooks
uv run pre-commit install
```

### Usage (CLI)

```bash
# List connected devices
uv run omniclone devices

# List installed apps
uv run omniclone list-apps -s <DEVICE_SERIAL>

# Extract an APK
uv run omniclone pull -s <DEVICE_SERIAL> -p com.example.app
```

## Project Structure

```
OmniClone/
├── src/omniclone/
│   ├── core/          # ADB, Apktool, Signer wrappers + manifest editor
│   ├── cli/           # Command-line interface
│   ├── gui/           # CustomTkinter desktop UI
│   └── utils/         # Logging, helpers
├── bin/               # External binaries (adb, apktool, etc.)
├── workspace/         # Temporary decompiled APKs
├── output/            # Final cloned APKs
├── tests/             # Test suite
└── pyproject.toml     # Project config (uv, ruff, pytest)
```

## Development

```bash
# Run tests
uv run pytest

# Lint & format
uv run ruff check src/
uv run ruff format src/
```

## License

GPL-3.0 — see [LICENSE](LICENSE) for details.
