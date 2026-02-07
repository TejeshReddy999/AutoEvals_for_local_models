"""Main entry point for Auto-Evals CLI."""

import argparse
import logging
import os
import sys
import time
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from auto_evals.agents.orchestrator import run_eval_research


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


console = Console()


DEFAULT_OUTPUT_FILE: str = "eval_suite.json"


def _get_target_path(
    cli_value: Optional[str] = None,
) -> str:
    """Get target path from CLI or environment.

    Args:
        cli_value: Value from CLI argument

    Returns:
        Target path string

    Raises:
        ValueError: If no target path provided
    """
    if cli_value:
        return cli_value

    env_value = os.getenv("AUTOEVALS_TARGET_PATH")
    if env_value:
        return env_value

    raise ValueError(
        "Target path must be provided via --target or AUTOEVALS_TARGET_PATH env var"
    )


def _get_model(
    cli_value: Optional[str] = None,
) -> Optional[str]:
    """Get model from CLI or environment.

    Args:
        cli_value: Value from CLI argument

    Returns:
        Model string or None for default
    """
    if cli_value:
        return cli_value

    return os.getenv("AUTOEVALS_MODEL")


def _setup_logging(
    debug: bool = False,
) -> None:
    """Setup logging configuration.

    Args:
        debug: Whether to enable debug logging
    """
    level = logging.DEBUG if debug else logging.INFO
    logging.getLogger().setLevel(level)

    if debug:
        logger.debug("Debug logging enabled")


def _print_findings_summary(
    findings: list[dict],
    max_display: int = 20,
) -> None:
    """Print a summary of research findings.

    Args:
        findings: List of finding dicts
        max_display: Maximum number of findings to display
    """
    table = Table(title="Research Findings Summary")
    table.add_column("Importance", style="cyan", width=10)
    table.add_column("Category", style="magenta", width=15)
    table.add_column("Title", style="green")
    table.add_column("Eval Relevance", style="yellow", width=30)

    importance_colors = {
        "critical": "red",
        "high": "orange1",
        "medium": "yellow",
        "low": "dim",
    }

    for finding in findings[:max_display]:
        importance = finding.get("importance", "medium")
        color = importance_colors.get(importance, "white")
        eval_rel = finding.get("eval_relevance", "-")
        table.add_row(
            f"[{color}]{importance}[/{color}]",
            finding.get("category", "unknown"),
            finding.get("title", "Untitled")[:50],
            eval_rel[:40] if eval_rel else "-",
        )

    console.print(table)

    if len(findings) > max_display:
        console.print(f"[dim]... and {len(findings) - max_display} more findings[/dim]")


def _display_eval_suite(
    eval_suite: dict,
) -> None:
    """Display eval suite in a rich formatted panel.

    Args:
        eval_suite: Eval suite dict
    """
    eval_cases = eval_suite.get("eval_cases", [])
    capability_evals = eval_suite.get("capability_evals", [])
    regression_evals = eval_suite.get("regression_evals", [])
    edge_case_evals = eval_suite.get("edge_case_evals", [])

    console.print(Panel(
        f"[bold]{eval_suite.get('name', 'Eval Suite')}[/bold]\n\n"
        f"Target: {eval_suite.get('target_agent', 'unknown')}\n"
        f"Description: {eval_suite.get('description', '')}\n\n"
        f"[cyan]Eval Cases:[/cyan] {len(eval_cases)}\n"
        f"[green]Capability:[/green] {len(capability_evals)}\n"
        f"[yellow]Regression:[/yellow] {len(regression_evals)}\n"
        f"[red]Edge Cases:[/red] {len(edge_case_evals)}",
        title="Eval Suite",
        border_style="blue",
    ))

    if eval_cases:
        table = Table(title="Eval Cases")
        table.add_column("ID", style="cyan")
        table.add_column("Name", style="green")
        table.add_column("Category", style="magenta")
        table.add_column("Graders", style="yellow")

        for case in eval_cases[:15]:
            graders = case.get("graders", [])
            table.add_row(
                case.get("task_id", "?"),
                case.get("name", "Unnamed")[:40],
                case.get("category", "unknown"),
                str(len(graders)),
            )

        console.print(table)

        if len(eval_cases) > 15:
            console.print(f"[dim]... and {len(eval_cases) - 15} more cases[/dim]")


def main() -> int:
    """Main entry point for Auto-Evals.

    Returns:
        Exit code (0 for success, 1 for error)
    """
    parser = argparse.ArgumentParser(
        description="Deep research agent for analyzing agent code and generating evals",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
    # Analyze a local agent codebase
    uv run python -m auto_evals --target /path/to/agent/code

    # Analyze a GitHub repository
    uv run python -m auto_evals --target https://github.com/owner/repo

    # Save output to a specific file
    uv run python -m auto_evals --target /path/to/agent --output my_evals.json

    # Use a specific model
    uv run python -m auto_evals --target /path/to/agent --model anthropic:claude-sonnet-4-5-20250929

    # Enable debug logging
    uv run python -m auto_evals --target /path/to/agent --debug

    # Using environment variables
    export AUTOEVALS_TARGET_PATH=/path/to/agent
    export ANTHROPIC_API_KEY=your-api-key
    uv run python -m auto_evals
""",
    )

    parser.add_argument(
        "--target",
        "-t",
        type=str,
        help="Path to agent code (local directory or GitHub URL)",
    )

    parser.add_argument(
        "--output",
        "-o",
        type=str,
        default=DEFAULT_OUTPUT_FILE,
        help=f"Output file for eval suite (default: {DEFAULT_OUTPUT_FILE})",
    )

    parser.add_argument(
        "--model",
        "-m",
        type=str,
        help="Model to use in 'provider:model' format (e.g., anthropic:claude-sonnet-4-5-20250929)",
    )

    parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["json", "yaml"],
        default="json",
        help="Output format (default: json)",
    )

    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Don't save results to file, only display",
    )

    parser.add_argument(
        "--debug",
        "-d",
        action="store_true",
        help="Enable debug logging",
    )

    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Suppress progress output",
    )

    parser.add_argument(
        "--aws-sandbox",
        action="store_true",
        help="Use AWS Bedrock Code Interpreter instead of local sandbox. "
             "Automatically uses Bedrock model unless --model is specified.",
    )

    args = parser.parse_args()

    _setup_logging(args.debug)

    try:
        target_path = _get_target_path(args.target)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        return 1

    model = _get_model(args.model)

    if not args.quiet:
        console.print("[bold blue]Auto-Evals[/bold blue]")
        console.print(f"Analyzing: {target_path}")
        if model:
            console.print(f"Model: {model}")
        console.print("")

    start_time = time.time()

    try:
        output_file = None if args.no_save else args.output
        use_aws_sandbox = args.aws_sandbox or os.getenv("USE_AWS_SANDBOX", "").lower() == "true"
        result = run_eval_research(
            target_path=target_path,
            output_file=output_file,
            model=model,
            use_aws_sandbox=use_aws_sandbox,
        )
    except Exception as e:
        logger.exception("Failed to run eval research")
        console.print(f"[red]Error during analysis:[/red] {e}")
        return 1

    elapsed = time.time() - start_time
    minutes = int(elapsed // 60)
    seconds = elapsed % 60

    if not args.quiet:
        if minutes > 0:
            console.print(f"\n[green]Completed in {minutes} minutes and {seconds:.1f} seconds[/green]")
        else:
            console.print(f"\n[green]Completed in {seconds:.1f} seconds[/green]")

    findings = result.get("findings", [])
    eval_suite = result.get("eval_suite", {})

    if findings and not args.quiet:
        console.print("\n")
        _print_findings_summary(findings)

    if eval_suite and eval_suite.get("eval_cases"):
        if not args.quiet:
            console.print("\n")
            _display_eval_suite(eval_suite)

        if not args.no_save:
            console.print(f"\n[green]Eval suite saved to:[/green] {args.output}")
    else:
        console.print("[yellow]No eval cases generated[/yellow]")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
