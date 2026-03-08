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

    # ── clone ─────────────────────────────────────────────────────────
    clone = sub.add_parser("clone", help="Clone an app with a new package name")
    clone.add_argument("-s", "--serial", default=None, help="Device serial (omit to use --apk)")
    clone.add_argument("-p", "--package", required=True, help="Original package name")
    clone.add_argument("--suffix", required=True, help="Suffix for the cloned package")
    clone.add_argument("--label", default=None, help="Display name for the clone")
    clone.add_argument("--apk", default=None, help="Path to local APK (skip device pull)")
    clone.add_argument("--no-install", action="store_true", help="Don't install after cloning")

    # ── batch-clone ───────────────────────────────────────────────────
    batch = sub.add_parser("batch-clone", help="Create multiple clones of an app")
    batch.add_argument("-s", "--serial", default=None, help="Device serial")
    batch.add_argument("-p", "--package", required=True, help="Original package name")
    batch.add_argument("--count", type=int, required=True, help="Number of clones to create")
    batch.add_argument(
        "--suffix-pattern", default="clone{n}", help="Suffix pattern (use {n} for number)"
    )
    batch.add_argument(
        "--label-pattern",
        default="{name} Clone {n}",
        help="Label pattern ({n}=number, {name}=original)",
    )
    batch.add_argument("--original-label", default="App", help="Original app display name")
    batch.add_argument("--apk", default=None, help="Path to local APK")
    batch.add_argument("--no-install", action="store_true", help="Don't install after cloning")

    # ── clone-whatsapp ─────────────────────────────────────────────────
    wa = sub.add_parser("clone-whatsapp", help="Clone WhatsApp with signature bypass")
    wa.add_argument("-s", "--serial", required=True, help="Device serial number")
    wa.add_argument(
        "--count", type=int, default=1, help="Number of clones to create (default: 1)"
    )
    wa.add_argument("--apk", default=None, help="Path to local WhatsApp APK (skip device pull)")
    wa.add_argument("--no-install", action="store_true", help="Don't install after cloning")

    # ── clean ─────────────────────────────────────────────────────────
    sub.add_parser("clean", help="Remove temporary files from workspace")

    # ── check-deps ────────────────────────────────────────────────────
    sub.add_parser("check-deps", help="Verify all required external tools are installed")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    # Commands that don't need ADB
    if args.command == "check-deps":
        from omniclone.utils.deps import check_all_tools

        report = check_all_tools()
        all_ok = True
        for name, status in report.items():
            icon = "✓" if status.found else "✗"
            path_info = status.path or "NOT FOUND"
            print(f"  {icon} {name}: {path_info}")
            if not status.found:
                print(f"      → {status.hint}")
                all_ok = False
        return 0 if all_ok else 1

    if args.command == "clean":
        from omniclone.core.engine import CloneEngine

        engine = CloneEngine()
        engine.cleanup_workspace()
        print("  Workspace cleaned.")
        return 0

    # Commands that need ADB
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

    elif args.command == "clone":
        from pathlib import Path

        from omniclone.core.engine import CloneConfig, CloneEngine

        config = CloneConfig(
            package=args.package,
            new_suffix=args.suffix,
            new_label=args.label,
            serial=None if args.no_install else args.serial,
        )

        def _progress(step_name: str, step: int, total: int) -> None:
            print(f"  [{step}/{total}] {step_name}...")

        engine = CloneEngine()

        if args.apk:
            result = engine.clone_from_apk(Path(args.apk), config, on_progress=_progress)
        else:
            if not args.serial:
                print("Error: --serial is required when not using --apk", file=sys.stderr)
                return 1
            result = engine.clone(config, on_progress=_progress)

        if result.success:
            print(f"\n  Done: cloned to {result.new_package}")
            if result.signed_apk:
                print(f"  APK: {result.signed_apk}")
            if result.installed:
                print("  Installed on device")
        else:
            print(f"\n  Clone failed: {result.error}", file=sys.stderr)
            return 1

    elif args.command == "batch-clone":
        from pathlib import Path

        from omniclone.core.engine import BatchConfig, CloneEngine

        batch_config = BatchConfig(
            package=args.package,
            count=args.count,
            suffix_pattern=args.suffix_pattern,
            label_pattern=args.label_pattern,
            original_label=args.original_label,
            serial=None if args.no_install else args.serial,
        )

        def _progress(step_name: str, step: int, total: int) -> None:
            print(f"  [{step}/{total}] {step_name}...")

        engine = CloneEngine()
        apk_path = Path(args.apk) if args.apk else None

        if apk_path is None and not args.serial:
            print("Error: --serial is required when not using --apk", file=sys.stderr)
            return 1

        results = engine.batch_clone(batch_config, apk_path=apk_path, on_progress=_progress)

        successes = sum(1 for r in results if r.success)
        failures = len(results) - successes
        print(f"\n  Done: {successes} cloned, {failures} failed")
        for r in results:
            status = "✓" if r.success else "✗"
            print(f"  {status} {r.new_package}")
            if not r.success:
                print(f"      Error: {r.error}")

        if failures > 0:
            return 1

    elif args.command == "clone-whatsapp":
        from pathlib import Path

        from omniclone.core.engine import CloneConfig, CloneEngine

        def _progress(step_name: str, step: int, total: int) -> None:
            print(f"  [{step}/{total}] {step_name}...")

        engine = CloneEngine()

        # Pull APK if not provided (merged with splits for native libs)
        if args.apk:
            apk_path = Path(args.apk)
        else:
            print("  Pulling WhatsApp APK from device (merging splits)...")
            apk_path = adb.pull_apk_merged(args.serial, "com.whatsapp", engine.workspace)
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
                print(f"  Done: {result.new_package}")
                if result.signed_apk:
                    print(f"    APK: {result.signed_apk}")
                if result.installed:
                    print("    Installed on device")
            else:
                print(f"  Failed: {result.error}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
