"""Command-line interface for Puzzle Book Factory."""

import sys
from pathlib import Path
from typing import Optional

import click
import yaml

from .orchestrator import Orchestrator
from .utils.helpers import load_niches, load_settings


def _make_orchestrator() -> Orchestrator:
    """Instantiate the Orchestrator, handling settings load errors gracefully."""
    try:
        return Orchestrator()
    except Exception as exc:
        click.echo(f"Warning: could not load settings ({exc}). Using defaults.", err=True)
        return Orchestrator(settings={})


@click.group()
@click.version_option(version="1.0.0", prog_name="puzzle-book-factory")
def cli() -> None:
    """Puzzle Book Factory – automated KDP puzzle book pipeline."""


# ---------------------------------------------------------------------------
# build command
# ---------------------------------------------------------------------------

@cli.command()
@click.option(
    "--niche", "-n", required=True, help="Niche key (e.g. gardening, nurses, christmas)"
)
@click.option(
    "--puzzle-type",
    "-p",
    required=True,
    type=click.Choice(["word_search", "sudoku", "maze", "crossword", "combo", "window_sudoku", "star_sudoku", "samurai_sudoku"], case_sensitive=False),
    help="Type of puzzle to generate",
)
@click.option("--seed", "-s", default=None, type=int, help="Random seed for reproducibility")
@click.option(
    "--override-limit",
    is_flag=True,
    default=False,
    help="Bypass the daily publish limit (use with caution)",
)
def build(niche: str, puzzle_type: str, seed: Optional[int], override_limit: bool) -> None:
    """Build a single puzzle book for NICHE with PUZZLE_TYPE."""
    orch = _make_orchestrator()

    click.echo(f"\n📚 Building {puzzle_type.replace('_', ' ').title()} book for niche: {niche}")
    click.echo("─" * 50)

    status = orch._limiter.get_status()
    click.echo(
        f"   Today's publishes: {status['today_count']} / {status['hard_limit']}"
    )
    if status.get("warn"):
        click.secho("   ⚠️  Warning: approaching daily limit!", fg="yellow")

    click.echo("\n   Step 1/8  Generating word list…")
    click.echo("   Step 2/8  Generating metadata…")
    click.echo("   Step 3/8  Generating puzzles…")
    click.echo("   Step 4/8  Building interior PDF…")
    click.echo("   Step 5/8  Generating cover…")
    click.echo("   Step 6/8  Building cover recommendation…")
    click.echo("   Step 7/8  Generating AI disclosure…")
    click.echo("   Step 8/8  Packaging…\n")

    try:
        output_dir = orch.build_book(
            niche=niche,
            puzzle_type=puzzle_type,
            seed=seed,
            override_limit=override_limit,
        )
        click.secho(f"\n✅ Book built successfully!", fg="green")
        click.echo(f"   Output directory: {output_dir}")
    except RuntimeError as exc:
        click.secho(f"\n❌ Build failed: {exc}", fg="red")
        sys.exit(1)


# ---------------------------------------------------------------------------
# series command
# ---------------------------------------------------------------------------

@cli.command()
@click.option("--niche", "-n", required=True, help="Niche key to build all puzzle types for")
@click.option(
    "--override-limit",
    is_flag=True,
    default=False,
    help="Bypass the daily publish limit",
)
def series(niche: str, override_limit: bool) -> None:
    """Build the full recommended series for a NICHE."""
    orch = _make_orchestrator()

    try:
        niches_data = load_niches()
    except Exception:
        niches_data = {}

    niche_info = None
    for _cat, niche_map in niches_data.items():
        if isinstance(niche_map, dict) and niche in niche_map:
            niche_info = niche_map[niche]
            break

    if niche_info:
        puzzle_types = niche_info.get("recommended_puzzles", [])
        click.echo(
            f"\n📚 Building series for: {niche_info.get('display_name', niche)}"
        )
        click.echo(f"   Puzzle types: {', '.join(puzzle_types)}")
    else:
        click.echo(f"\n📚 Building series for niche: {niche}")

    click.echo("─" * 50)

    results = orch.build_series(niche=niche, override_limit=override_limit)

    if results:
        click.secho(f"\n✅ Series complete! {len(results)} book(s) built:", fg="green")
        for path in results:
            click.echo(f"   → {path}")
    else:
        click.secho("\n⚠️  No books were built.", fg="yellow")


# ---------------------------------------------------------------------------
# batch command
# ---------------------------------------------------------------------------

@cli.command()
@click.option(
    "--file",
    "-f",
    required=True,
    type=click.Path(exists=True, file_okay=True, dir_okay=False),
    help="Path to a YAML batch queue file",
)
def batch(file: str) -> None:
    """Process a YAML batch queue file of book builds.

    The YAML file should contain a list of items, each with:
    - niche (required)
    - puzzle_type (required)
    - seed (optional)
    - override_limit (optional, bool)

    Example::

        - niche: gardening
          puzzle_type: word_search
        - niche: nurses
          puzzle_type: sudoku
          seed: 42
    """
    with open(file, "r", encoding="utf-8") as fh:
        queue = yaml.safe_load(fh)

    if not isinstance(queue, list):
        click.secho("Error: batch file must be a YAML list of build items.", fg="red")
        sys.exit(1)

    click.echo(f"\n📋 Batch queue: {len(queue)} item(s) from {file}")
    click.echo("─" * 50)

    orch = _make_orchestrator()
    success = 0
    failed = 0

    for i, item in enumerate(queue, start=1):
        niche = item.get("niche", "")
        puzzle_type = item.get("puzzle_type", "word_search")
        seed = item.get("seed")
        override = item.get("override_limit", False)

        if not niche:
            click.secho(f"  [{i}] SKIP – missing 'niche'", fg="yellow")
            continue

        click.echo(f"\n  [{i}/{len(queue)}] {niche} / {puzzle_type}…")

        if not orch._limiter.can_publish() and not override:
            click.secho("  Daily limit reached – stopping batch.", fg="yellow")
            break

        try:
            path = orch.build_book(
                niche=niche,
                puzzle_type=puzzle_type,
                seed=seed,
                override_limit=override,
            )
            click.secho(f"  ✅ → {path}", fg="green")
            success += 1
        except Exception as exc:
            click.secho(f"  ❌ Failed: {exc}", fg="red")
            failed += 1

    click.echo(f"\n{'─'*50}")
    click.echo(f"Batch complete: {success} succeeded, {failed} failed.")


# ---------------------------------------------------------------------------
# status command
# ---------------------------------------------------------------------------

@cli.command()
def status() -> None:
    """Show daily publish limit status."""
    orch = _make_orchestrator()
    s = orch._limiter.get_status()

    click.echo("\n📊 Daily Publish Status")
    click.echo("─" * 40)
    click.echo(f"  Today's publishes : {s['today_count']}")
    click.echo(f"  Recommended limit : {s['limit']}")
    click.echo(f"  Hard limit        : {s['hard_limit']}")
    click.echo(f"  Remaining today   : {s['remaining']}")

    if s["can_publish"]:
        click.secho("  Status: READY TO PUBLISH ✅", fg="green")
    else:
        click.secho("  Status: LIMIT REACHED ❌", fg="red")

    if s.get("warn") and s["can_publish"]:
        click.secho("  ⚠️  Approaching daily limit – be careful!", fg="yellow")

    # Show recent history
    history = orch._limiter.get_history(days=7)
    if history:
        click.echo("\n  Last 7 days:")
        for entry in history[-10:]:
            click.echo(
                f"    {entry.get('date')}  {entry.get('niche','?'):20s}  "
                f"{entry.get('puzzle_type','?')}"
            )


# ---------------------------------------------------------------------------
# niches command
# ---------------------------------------------------------------------------

@cli.command()
def niches() -> None:
    """List all available niches."""
    try:
        niches_data = load_niches()
    except Exception as exc:
        click.secho(f"Could not load niches: {exc}", fg="red")
        sys.exit(1)

    click.echo("\n📚 Available Niches\n")

    for category, niche_map in niches_data.items():
        if not isinstance(niche_map, dict):
            continue
        click.secho(f"  [{category.upper()}]", fg="cyan", bold=True)
        for key, info in niche_map.items():
            display = info.get("display_name", key) if isinstance(info, dict) else key
            recommended = (
                ", ".join(info.get("recommended_puzzles", []))
                if isinstance(info, dict)
                else ""
            )
            click.echo(f"    {key:<25}  {display:<30}  [{recommended}]")
        click.echo()


# ---------------------------------------------------------------------------
# metadata command
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# cluster command
# ---------------------------------------------------------------------------

@cli.command()
@click.option("--niche", "-n", required=True, help="Niche key (e.g. nurses, gardening)")
@click.option(
    "--max-books",
    "-m",
    default=22,
    type=click.IntRange(1, 22),
    help="Maximum books to generate (default: 22)",
)
@click.option("--seed", "-s", default=None, type=int, help="Base random seed")
@click.option(
    "--override-limit",
    is_flag=True,
    default=False,
    help="Bypass the daily publish limit",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Show the cluster plan without building anything",
)
def cluster(
    niche: str,
    max_books: int,
    seed: Optional[int],
    override_limit: bool,
    dry_run: bool,
) -> None:
    """Build a full cluster of 15-22 variant books for a NICHE.

    Generates difficulty variants, large print, combos, volumes,
    seasonal editions, sub-niche drill-downs, and travel format –
    all from a single command.
    """
    from .cluster_builder import build_cluster_plan, print_cluster_plan

    orch = _make_orchestrator()

    click.echo(f"\n🏭 Niche Cluster Builder: {niche}")
    click.echo("═" * 55)

    plan = build_cluster_plan(niche, max_books=max_books)
    click.echo(print_cluster_plan(niche, plan))

    if dry_run:
        click.secho("\n📋 Dry run – no books built.", fg="cyan")
        return

    click.echo(f"\n🚀 Building {len(plan)} books…\n")

    try:
        results = orch.build_niche_cluster(
            niche=niche,
            max_books=max_books,
            base_seed=seed,
            override_limit=override_limit,
            dry_run=False,
        )
        click.secho(
            f"\n✅ Cluster complete! {len(results)} book(s) built:", fg="green"
        )
        for path in results:
            click.echo(f"   → {path}")
    except RuntimeError as exc:
        click.secho(f"\n❌ Cluster build failed: {exc}", fg="red")
        sys.exit(1)


# ---------------------------------------------------------------------------
# metadata command
# ---------------------------------------------------------------------------

@cli.command()
@click.option("--niche", "-n", required=True, help="Niche key")
@click.option(
    "--puzzle-type",
    "-p",
    required=True,
    type=click.Choice(["word_search", "sudoku", "maze", "crossword", "combo", "window_sudoku", "star_sudoku", "samurai_sudoku"], case_sensitive=False),
    help="Puzzle type",
)
def metadata(niche: str, puzzle_type: str) -> None:
    """Generate and display KDP metadata for a niche/puzzle combination."""
    orch = _make_orchestrator()

    click.echo(f"\n🔍 Generating metadata for: {niche} / {puzzle_type}")
    click.echo("─" * 50)

    try:
        meta = orch.generate_metadata_only(niche, puzzle_type)
        click.echo(f"\n  Title:     {meta.get('title', '')}")
        click.echo(f"  Subtitle:  {meta.get('subtitle', '')}")
        click.echo(f"  Price:     ${meta.get('price', '7.99')}")
        click.echo(f"\n  Description:\n  {meta.get('description', '')}")
        click.echo(f"\n  Keywords:")
        for i, kw in enumerate(meta.get("keywords", []), start=1):
            click.echo(f"    {i}. {kw}")
        click.echo(f"\n  Categories:")
        for cat in meta.get("categories", []):
            click.echo(f"    - {cat}")
    except Exception as exc:
        click.secho(f"\n❌ Metadata generation failed: {exc}", fg="red")
        sys.exit(1)


if __name__ == "__main__":
    cli()
