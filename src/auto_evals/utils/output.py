"""Output formatting and saving utilities."""

import json
import logging
from datetime import (
    datetime,
    timezone,
)
from pathlib import Path
from typing import (
    Any,
    Optional,
)

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from auto_evals.models.state import (
    EvalSuite,
    ResearchFinding,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


console = Console()


def print_findings_summary(
    findings: list[ResearchFinding],
    max_display: int = 20,
) -> None:
    """Print a summary of research findings.

    Args:
        findings: List of research findings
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
        color = importance_colors.get(finding.importance, "white")
        table.add_row(
            f"[{color}]{finding.importance}[/{color}]",
            finding.category,
            finding.title[:50],
            finding.eval_relevance[:40] if finding.eval_relevance else "-",
        )

    console.print(table)

    if len(findings) > max_display:
        console.print(f"[dim]... and {len(findings) - max_display} more findings[/dim]")


def format_eval_report(
    eval_suite: EvalSuite,
    findings: list[ResearchFinding],
) -> str:
    """Format a complete evaluation report.

    Args:
        eval_suite: The generated eval suite
        findings: Research findings used to generate evals

    Returns:
        Formatted report string
    """
    lines = [
        "=" * 80,
        f"EVALUATION SUITE REPORT",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "=" * 80,
        "",
        f"Target: {eval_suite.target_agent}",
        f"Suite Name: {eval_suite.name}",
        f"Description: {eval_suite.description}",
        "",
        "-" * 40,
        "SUMMARY",
        "-" * 40,
        f"Total Eval Cases: {len(eval_suite.eval_cases)}",
        f"Capability Evals: {len(eval_suite.capability_evals)}",
        f"Regression Evals: {len(eval_suite.regression_evals)}",
        f"Edge Case Evals: {len(eval_suite.edge_case_evals)}",
        f"Research Findings: {len(findings)}",
        "",
        "-" * 40,
        "EVAL CASES",
        "-" * 40,
    ]

    for eval_case in eval_suite.eval_cases:
        lines.extend([
            "",
            f"[{eval_case.task_id}] {eval_case.name}",
            f"  Category: {eval_case.category}",
            f"  Description: {eval_case.description[:100]}...",
            f"  Graders: {len(eval_case.graders)}",
            f"  Tags: {', '.join(eval_case.tags) if eval_case.tags else 'none'}",
        ])

    lines.extend([
        "",
        "=" * 80,
        "END OF REPORT",
        "=" * 80,
    ])

    return "\n".join(lines)


def save_eval_suite(
    eval_suite: EvalSuite,
    output_path: str,
    findings: Optional[list[ResearchFinding]] = None,
    format: str = "json",
) -> None:
    """Save eval suite to a file.

    Args:
        eval_suite: The eval suite to save
        output_path: Path to save to
        findings: Optional findings to include
        format: Output format (json or yaml)
    """
    logger.info(f"Saving eval suite to: {output_path}")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    data: dict[str, Any] = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generator": "auto-evals",
            "version": "0.1.0",
        },
        "eval_suite": eval_suite.model_dump(),
    }

    if findings:
        data["findings"] = [f.model_dump() for f in findings]

    if format == "json":
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str)
    else:
        try:
            import yaml
            with open(path, "w") as f:
                yaml.dump(data, f, default_flow_style=False)
        except ImportError:
            logger.warning("PyYAML not installed, falling back to JSON")
            json_path = path.with_suffix(".json")
            with open(json_path, "w") as f:
                json.dump(data, f, indent=2, default=str)

    logger.info(f"Eval suite saved successfully")


def display_eval_suite(
    eval_suite: EvalSuite,
) -> None:
    """Display eval suite in a rich formatted panel.

    Args:
        eval_suite: The eval suite to display
    """
    console.print(Panel(
        f"[bold]{eval_suite.name}[/bold]\n\n"
        f"Target: {eval_suite.target_agent}\n"
        f"Description: {eval_suite.description}\n\n"
        f"[cyan]Eval Cases:[/cyan] {len(eval_suite.eval_cases)}\n"
        f"[green]Capability:[/green] {len(eval_suite.capability_evals)}\n"
        f"[yellow]Regression:[/yellow] {len(eval_suite.regression_evals)}\n"
        f"[red]Edge Cases:[/red] {len(eval_suite.edge_case_evals)}",
        title="Eval Suite",
        border_style="blue",
    ))

    if eval_suite.eval_cases:
        table = Table(title="Eval Cases")
        table.add_column("ID", style="cyan")
        table.add_column("Name", style="green")
        table.add_column("Category", style="magenta")
        table.add_column("Graders", style="yellow")

        for case in eval_suite.eval_cases[:15]:
            table.add_row(
                case.task_id,
                case.name[:40],
                case.category,
                str(len(case.graders)),
            )

        console.print(table)

        if len(eval_suite.eval_cases) > 15:
            console.print(f"[dim]... and {len(eval_suite.eval_cases) - 15} more cases[/dim]")
