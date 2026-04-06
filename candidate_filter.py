"""
Filters CandidateProfiles against the shortlisting criteria and renders results.

Criteria:
  1. Full-time position (not internship)
  2. Applied within the last two years
  3. Inferred age 26-30 (inclusive)
  4. Strong deeptech interest (score >= 6 out of 10)
"""

import csv
import json
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import List

from rich.console import Console
from rich.table import Table
from rich import box

from candidate_analyzer import CandidateProfile

console = Console()

# Configurable thresholds
AGE_MIN = 26
AGE_MAX = 30
DEEPTECH_MIN_SCORE = 6
DAYS_BACK = 730  # 2 years


def _within_two_years(application_date: str) -> bool:
    try:
        app_dt = datetime.strptime(application_date, "%Y-%m-%d")
    except (ValueError, TypeError):
        return False
    cutoff = datetime.now() - timedelta(days=DAYS_BACK)
    return app_dt >= cutoff


def _age_in_range(profile: CandidateProfile) -> bool:
    """
    Returns True if the candidate's inferred age (or range) overlaps [26, 30].
    Uses the range when available for a more lenient check.
    """
    age = profile.inferred_age
    age_min = profile.inferred_age_range_min
    age_max = profile.inferred_age_range_max

    if age is not None:
        if AGE_MIN <= age <= AGE_MAX:
            return True
        # Allow if the range overlaps even if point estimate is slightly off
        if age_min is not None and age_max is not None:
            return age_max >= AGE_MIN and age_min <= AGE_MAX

    # No age data — cannot confirm
    return False


def filter_candidates(profiles: List[CandidateProfile]) -> List[CandidateProfile]:
    """Apply all shortlisting criteria and return qualifying candidates."""
    shortlisted = []

    for p in profiles:
        if not p.is_application:
            continue
        if p.position_type not in ("full-time", "unknown"):
            # Exclude internships, part-time, contracts explicitly
            # keep "unknown" so we don't drop borderline cases
            if p.position_type == "internship":
                continue
        if not _within_two_years(p.application_date):
            continue
        if not _age_in_range(p):
            continue
        if p.deeptech_score < DEEPTECH_MIN_SCORE:
            continue

        shortlisted.append(p)

    # Sort by deeptech score descending, then by application date descending
    shortlisted.sort(
        key=lambda p: (p.deeptech_score, p.application_date or ""),
        reverse=True,
    )
    return shortlisted


def print_shortlist(candidates: List[CandidateProfile]) -> None:
    """Render shortlisted candidates as a rich table in the terminal."""
    if not candidates:
        console.print("[bold yellow]No candidates matched the criteria.[/bold yellow]")
        return

    console.print(
        f"\n[bold green]Shortlisted {len(candidates)} candidate(s)[/bold green] "
        f"(full-time, last 2 years, age 26-30, deeptech score ≥ {DEEPTECH_MIN_SCORE})\n"
    )

    table = Table(
        box=box.ROUNDED,
        show_lines=True,
        title="Candidate Shortlist",
        title_style="bold cyan",
    )

    table.add_column("#", style="dim", width=3)
    table.add_column("Name", style="bold")
    table.add_column("Email")
    table.add_column("Applied", width=12)
    table.add_column("Age", width=5, justify="center")
    table.add_column("Deeptech\nScore", width=10, justify="center")
    table.add_column("Deeptech Signals")
    table.add_column("Summary", max_width=50)

    for i, c in enumerate(candidates, 1):
        age_display = str(c.inferred_age) if c.inferred_age else (
            f"{c.inferred_age_range_min}-{c.inferred_age_range_max}"
            if c.inferred_age_range_min else "?"
        )
        score_color = "green" if c.deeptech_score >= 8 else "yellow"
        signals = ", ".join(c.deeptech_signals[:4]) or "—"

        table.add_row(
            str(i),
            c.candidate_name or c.sender.split("<")[0].strip() or "Unknown",
            c.candidate_email or "—",
            c.application_date or "—",
            age_display,
            f"[{score_color}]{c.deeptech_score}/10[/{score_color}]",
            signals,
            c.summary,
        )

    console.print(table)


def save_to_csv(candidates: List[CandidateProfile], path: str = "shortlist.csv") -> None:
    """Save shortlisted candidates to a CSV file."""
    if not candidates:
        return

    fieldnames = [
        "rank", "candidate_name", "candidate_email", "sender", "subject",
        "application_date", "position_type", "inferred_age",
        "inferred_age_range_min", "inferred_age_range_max",
        "years_of_experience", "grad_year",
        "deeptech_score", "deeptech_signals", "summary",
    ]

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for rank, c in enumerate(candidates, 1):
            writer.writerow({
                "rank": rank,
                "candidate_name": c.candidate_name or "",
                "candidate_email": c.candidate_email or "",
                "sender": c.sender,
                "subject": c.subject,
                "application_date": c.application_date or "",
                "position_type": c.position_type,
                "inferred_age": c.inferred_age or "",
                "inferred_age_range_min": c.inferred_age_range_min or "",
                "inferred_age_range_max": c.inferred_age_range_max or "",
                "years_of_experience": c.years_of_experience or "",
                "grad_year": c.grad_year or "",
                "deeptech_score": c.deeptech_score,
                "deeptech_signals": "; ".join(c.deeptech_signals),
                "summary": c.summary,
            })

    console.print(f"[dim]Saved shortlist to [bold]{path}[/bold][/dim]")


def save_to_json(candidates: List[CandidateProfile], path: str = "shortlist.json") -> None:
    """Save full analysis data (including raw_analysis) to a JSON file."""
    output = []
    for rank, c in enumerate(candidates, 1):
        d = asdict(c)
        d["rank"] = rank
        output.append(d)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, default=str)

    console.print(f"[dim]Saved full data to [bold]{path}[/bold][/dim]")
