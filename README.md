# Email Candidate Filter

Pulls all job-application emails from Gmail and shortlists candidates who:

| Criterion | Value |
|-----------|-------|
| Position type | Full-time only (internships excluded) |
| Application window | Last 2 years |
| Inferred age | 26–30 |
| Deeptech interest | Score ≥ 6 / 10 |

Age is inferred from graduation year, years of experience, and similar signals in the email body. Deeptech scoring covers: AI/ML research, quantum computing, biotech/genomics, advanced robotics, semiconductors, fusion, space tech, etc.

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Anthropic API key

```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY
```

### 3. Set up Gmail API access

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project (or select an existing one).
3. Enable the **Gmail API** for the project.
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth client ID**.
5. Choose **Desktop app**, download the JSON, and save it as `credentials.json` in this directory.
6. Add your Gmail address as a test user under **OAuth consent screen → Test users**.

The first run will open a browser for OAuth consent and cache the token in `token.json`.

---

## Usage

```bash
python main.py
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--max-emails` | 500 | Max emails to fetch from Gmail |
| `--deeptech-min` | 6 | Minimum deeptech score (0–10) |
| `--age-min` | 26 | Minimum inferred age |
| `--age-max` | 30 | Maximum inferred age |
| `--credentials` | `credentials.json` | Path to Gmail OAuth credentials |
| `--token` | `token.json` | Path to cached OAuth token |
| `--output` | `shortlist` | Base name for output files |
| `--no-csv` | — | Skip CSV output |
| `--no-json` | — | Skip JSON output |

### Example

```bash
# Stricter deeptech filter, scan more emails
python main.py --max-emails 1000 --deeptech-min 7

# Wider age range
python main.py --age-min 24 --age-max 32
```

---

## Output

After running, two files are created:

- **`shortlist.csv`** — spreadsheet-ready summary (name, email, age, score, signals, …)
- **`shortlist.json`** — full analysis data including raw Claude output

The terminal also prints a formatted table of shortlisted candidates ranked by deeptech score.

---

## How it works

```
Gmail API  →  email_fetcher.py  →  raw emails
                                       ↓
                          candidate_analyzer.py  (Claude)
                                       ↓
                          candidate_filter.py  →  shortlist
                                       ↓
                              main.py  (CLI + output)
```

1. **`email_fetcher.py`** — authenticates with Gmail, runs a keyword search for application-related emails in the last 2 years, and yields parsed email dicts.
2. **`candidate_analyzer.py`** — sends each email to Claude with a structured prompt. Claude returns a JSON object with position type, age inference, deeptech score, signals, and a summary.
3. **`candidate_filter.py`** — applies the four criteria above, sorts by deeptech score, and renders/saves results.
4. **`main.py`** — ties everything together as a CLI with progress reporting.
