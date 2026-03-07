"""Tests for CLI commands."""

from __future__ import annotations

from omniclone.cli.main import build_parser


def test_clone_parser_accepts_required_args() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["clone", "-s", "DEVICE123", "-p", "com.example.app", "--suffix", "clone1"]
    )
    assert args.command == "clone"
    assert args.serial == "DEVICE123"
    assert args.package == "com.example.app"
    assert args.suffix == "clone1"


def test_clone_parser_with_label() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "clone",
            "-s",
            "DEVICE123",
            "-p",
            "com.example.app",
            "--suffix",
            "clone1",
            "--label",
            "My Clone",
        ]
    )
    assert args.label == "My Clone"


def test_clone_parser_from_apk() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["clone", "-p", "com.example.app", "--suffix", "clone1", "--apk", "/path/to/app.apk"]
    )
    assert args.apk == "/path/to/app.apk"
    assert args.serial is None


def test_clean_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(["clean"])
    assert args.command == "clean"


def test_check_deps_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(["check-deps"])
    assert args.command == "check-deps"


def test_batch_clone_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["batch-clone", "-s", "DEVICE123", "-p", "com.example.app", "--count", "5"]
    )
    assert args.command == "batch-clone"
    assert args.count == 5


def test_batch_clone_parser_custom_patterns() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "batch-clone",
            "-s",
            "DEVICE123",
            "-p",
            "com.example.app",
            "--count",
            "3",
            "--suffix-pattern",
            "v{n}",
            "--label-pattern",
            "App v{n}",
            "--original-label",
            "MyApp",
        ]
    )
    assert args.suffix_pattern == "v{n}"
    assert args.label_pattern == "App v{n}"
    assert args.original_label == "MyApp"
