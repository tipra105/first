"""
Analyzes raw email content using Claude to extract structured candidate information.

For each email Claude determines:
  - Whether it is a job application (and if so, full-time vs internship)
  - Candidate name and contact info
  - Inferred age (from graduation year, years of experience, etc.)
  - Deeptech interest signals and strength
  - A brief candidate summary
"""

import json
from dataclasses import dataclass, field
from typing import Optional

import anthropic

MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """\
You are a recruiting assistant that extracts structured information from job-application emails.
Respond ONLY with a valid JSON object — no markdown, no explanation.
"""

ANALYSIS_PROMPT = """\
Analyze the email below and extract candidate information.

Email metadata:
  From: {sender}
  Subject: {subject}
  Date: {date}

Email body:
{body}

Return a JSON object with EXACTLY these keys:

{{
  "is_application": true | false,
  "position_type": "full-time" | "internship" | "part-time" | "contract" | "unknown",
  "candidate_name": "<string or null>",
  "candidate_email": "<string or null>",
  "grad_year": <integer or null>,          // most recent graduation year inferred from the text
  "years_of_experience": <number or null>, // total professional experience in years
  "inferred_age": <integer or null>,       // best single estimate; null if cannot be inferred
  "inferred_age_range_min": <integer or null>,
  "inferred_age_range_max": <integer or null>,
  "deeptech_score": <0-10>,               // 0 = no deeptech interest, 10 = very strong
  "deeptech_signals": ["<signal1>", ...], // e.g. "ML research", "quantum computing", "robotics"
  "summary": "<1-2 sentence candidate summary>",
  "application_date": "<YYYY-MM-DD or null>"
}}

Age inference rules:
- If grad year (bachelor's) is present: inferred_age ≈ grad_year - 1999 + 22 (assume ~22 at BS graduation, started college ~4 years before grad, born ~18-22 years before starting)
  Simpler: age ≈ current_year(2026) - (grad_year - 22)  →  age ≈ 2048 - grad_year
- Adjust down 2 years if a master's grad year is given and it is the most recent degree.
- Also use explicit statements like "5 years of experience" combined with typical career-start age (~22-24).
- Set inferred_age_range_min/max to a ±2 window around inferred_age if uncertain.
- If no age signals exist, leave inferred_age and range as null.

Deeptech scoring guide:
  8-10: Primary focus on AI/ML research, quantum computing, biotech/genomics, advanced robotics, semiconductors, fusion energy, space tech
  5-7:  Significant experience in one deeptech area alongside other work
  2-4:  Peripheral mention of deeptech tools (e.g., uses PyTorch but no research context)
  0-1:  No deeptech connection

Only set is_application=true if the email is clearly a job/internship application from a candidate.
"""


@dataclass
class CandidateProfile:
    email_id: str
    sender: str
    subject: str
    date: str

    is_application: bool = False
    position_type: str = "unknown"
    candidate_name: Optional[str] = None
    candidate_email: Optional[str] = None

    grad_year: Optional[int] = None
    years_of_experience: Optional[float] = None
    inferred_age: Optional[int] = None
    inferred_age_range_min: Optional[int] = None
    inferred_age_range_max: Optional[int] = None

    deeptech_score: int = 0
    deeptech_signals: list = field(default_factory=list)

    summary: str = ""
    application_date: Optional[str] = None

    raw_analysis: dict = field(default_factory=dict)


def analyze_email(email: dict, client: anthropic.Anthropic) -> CandidateProfile:
    """
    Call Claude to analyze a single email and return a CandidateProfile.
    """
    prompt = ANALYSIS_PROMPT.format(
        sender=email["sender"],
        subject=email["subject"],
        date=email["date"].strftime("%Y-%m-%d"),
        body=email["body"] or email["snippet"],
    )

    message = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    )

    raw_text = message.content[0].text.strip()

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError:
        # Try to pull out a JSON object if Claude wrapped it in extra text
        import re
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        data = json.loads(match.group()) if match else {}

    profile = CandidateProfile(
        email_id=email["id"],
        sender=email["sender"],
        subject=email["subject"],
        date=email["date"].strftime("%Y-%m-%d"),
        raw_analysis=data,
    )

    profile.is_application = bool(data.get("is_application", False))
    profile.position_type = data.get("position_type", "unknown")
    profile.candidate_name = data.get("candidate_name")
    profile.candidate_email = data.get("candidate_email")
    profile.grad_year = data.get("grad_year")
    profile.years_of_experience = data.get("years_of_experience")
    profile.inferred_age = data.get("inferred_age")
    profile.inferred_age_range_min = data.get("inferred_age_range_min")
    profile.inferred_age_range_max = data.get("inferred_age_range_max")
    profile.deeptech_score = int(data.get("deeptech_score", 0))
    profile.deeptech_signals = data.get("deeptech_signals", [])
    profile.summary = data.get("summary", "")
    profile.application_date = data.get("application_date") or email["date"].strftime("%Y-%m-%d")

    return profile
