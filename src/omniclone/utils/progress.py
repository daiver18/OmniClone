"""Rich-based progress display for CLI operations."""

from __future__ import annotations

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn

console = Console()


def create_progress() -> Progress:
    """Create a configured Rich progress bar."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    )


def print_success(message: str) -> None:
    console.print(f"  [bold green]✓[/] {message}")


def print_error(message: str) -> None:
    console.print(f"  [bold red]✗[/] {message}")


def print_info(message: str) -> None:
    console.print(f"  [dim]→[/] {message}")
