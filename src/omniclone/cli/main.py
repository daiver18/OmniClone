"""OmniClone CLI entry point."""

from __future__ import annotations

import argparse
import sys

from omniclone import __version__
from omniclone.core.adb import ADBWrapper


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omniclone",
        description="Extract, batch clone & install Android apps via USB (ADB)",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", help="Available commands")

    # ── devices ───────────────────────────────────────────────────────
    sub.add_parser("devices", help="List connected Android devices")

    # ── list-apps ─────────────────────────────────────────────────────
    list_apps = sub.add_parser("list-apps", help="List installed apps on a device")
    list_apps.add_argument("-s", "--serial", required=True, help="Device serial number")
    list_apps.add_argument("--all", action="store_true", help="Include system apps")

    # ── pull ──────────────────────────────────────────────────────────
    pull = sub.add_parser("pull", help="Extract an APK from a device")
    pull.add_argument("-s", "--serial", required=True, help="Device serial number")
    pull.add_argument("-p", "--package", required=True, help="Package name to extract")
    pull.add_argument("-o", "--output", default="workspace", help="Output directory")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    try:
        adb = ADBWrapper()
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.command == "devices":
        devices = adb.devices()
        if not devices:
            print("No devices connected.")
            return 0
        for dev in devices:
            model = dev.model or "unknown"
            print(f"  {dev.serial}  ({model})  [{dev.status}]")

    elif args.command == "list-apps":
        packages = adb.list_packages(args.serial, third_party_only=not args.all)
        for pkg in sorted(packages):
            print(f"  {pkg}")

    elif args.command == "pull":
        from pathlib import Path

        out = Path(args.output)
        path = adb.pull_apk(args.serial, args.package, out)
        print(f"APK saved to {path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
