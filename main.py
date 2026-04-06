#!/usr/bin/env python3
"""
Email Candidate Filter
======================
Pulls job-application emails from Gmail and shortlists candidates who:
  - Applied for a full-time position (not an internship)
  - Applied within the last two years
  - Are inferred to be 26-30 years old
  - Have a strong interest in deeptech (score >= 6/10)

Usage:
  python main.py [options]

Options:
  --max-emails INT     Max emails to fetch (default: 500)
  --deeptech-min INT   Minimum deeptech score 0-10 (default: 6)
  --age-min INT        Minimum inferred age (default: 26)
  --age-max INT        Maximum inferred age (default: 30)
  --credentials PATH   Path to Gmail OAuth credentials JSON (default: credentials.json)
  --token PATH         Path to cached OAuth token (default: token.json)
  --output PATH        Base path for output files (default: shortlist)
  --no-csv             Skip CSV output
  --no-json            Skip JSON output
"""

import argparse
import os
import sys
from typing import List

from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

import anthropic
from email_fetcher import fetch_application_emails
from candidate_analyzer import analyze_email, CandidateProfile
from candidate_filter import filter_candidates, print_shortlist, save_to_csv, save_to_json

load_dotenv()
console = Console()


def parse_args():
    parser = argparse.ArgumentParser(
        description="Shortlist deeptech full-time job applicants from Gmail",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--max-emails", type=int, default=500)
    parser.add_argument("--deeptech-min", type=int, default=6)
    parser.add_argument("--age-min", type=int, default=26)
    parser.add_argument("--age-max", type=int, default=30)
    parser.add_argument("--credentials", default="credentials.json")
    parser.add_argument("--token", default="token.json")
    parser.add_argument("--output", default="shortlist")
    parser.add_argument("--no-csv", action="store_true")
    parser.add_argument("--no-json", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()

    # Inject filter thresholds into the filter module
    import candidate_filter as cf
    cf.DEEPTECH_MIN_SCORE = args.deeptech_min
    cf.AGE_MIN = args.age_min
    cf.AGE_MAX = args.age_max

    # Validate environment
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        console.print("[bold red]Error:[/bold red] ANTHROPIC_API_KEY not set. "
                      "Add it to your .env file or environment.")
        sys.exit(1)

    if not os.path.exists(args.credentials):
        console.print(
            f"[bold red]Error:[/bold red] Gmail credentials file not found: {args.credentials}\n"
            "See README for instructions on downloading OAuth credentials from Google Cloud Console."
        )
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # ── Step 1: Fetch emails ──────────────────────────────────────────────────
    console.print(f"\n[bold cyan]Step 1:[/bold cyan] Fetching up to {args.max_emails} emails from Gmail…")

    emails = []
    try:
        for email in fetch_application_emails(
            credentials_path=args.credentials,
            token_path=args.token,
            max_results=args.max_emails,
        ):
            emails.append(email)
            console.print(f"  [dim]Fetched {len(emails)} email(s)…[/dim]", end="\r")
    except Exception as exc:
        console.print(f"\n[bold red]Failed to fetch emails:[/bold red] {exc}")
        sys.exit(1)

    console.print(f"\n  Fetched [bold]{len(emails)}[/bold] emails.\n")

    if not emails:
        console.print("[yellow]No emails matched the search query.[/yellow]")
        sys.exit(0)

    # ── Step 2: Analyze with Claude ───────────────────────────────────────────
    console.print(f"[bold cyan]Step 2:[/bold cyan] Analyzing emails with Claude ({cf.MODEL if hasattr(cf, 'MODEL') else 'claude-sonnet-4-6'})…\n")

    profiles: List[CandidateProfile] = []
    failed = 0

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing…", total=len(emails))

        for email in emails:
            try:
                profile = analyze_email(email, client)
                profiles.append(profile)
            except Exception as exc:
                failed += 1
                console.print(f"  [dim red]Skipped email {email['id']}: {exc}[/dim red]")
            finally:
                progress.advance(task)

    applications = [p for p in profiles if p.is_application]
    console.print(
        f"\n  Analyzed [bold]{len(profiles)}[/bold] emails → "
        f"[bold]{len(applications)}[/bold] identified as job applications."
        + (f" ({failed} errors)" if failed else "")
    )

    # ── Step 3: Filter ────────────────────────────────────────────────────────
    console.print(f"\n[bold cyan]Step 3:[/bold cyan] Applying shortlist filters…")
    shortlisted = filter_candidates(profiles)

    # ── Step 4: Output ────────────────────────────────────────────────────────
    print_shortlist(shortlisted)

    if shortlisted:
        if not args.no_csv:
            save_to_csv(shortlisted, path=f"{args.output}.csv")
        if not args.no_json:
            save_to_json(shortlisted, path=f"{args.output}.json")

    console.print("\n[bold green]Done.[/bold green]\n")


if __name__ == "__main__":
    main()
