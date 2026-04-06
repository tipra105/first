"""
Gmail email fetcher using Google Gmail API with OAuth2.
Fetches emails that look like job applications from the last two years.
"""

import os
import base64
import email as email_lib
from datetime import datetime, timedelta
from typing import Iterator

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

# Search query to find job application emails
APPLICATION_KEYWORDS = (
    "application OR applied OR resume OR CV OR "
    "\"full-time\" OR \"full time\" OR \"software engineer\" OR "
    "\"data scientist\" OR \"machine learning\" OR \"research\" OR "
    "\"hiring\" OR \"job application\" OR \"position\" OR \"role\""
)


def _get_gmail_service(credentials_path: str, token_path: str):
    """Authenticate and return a Gmail API service object."""
    creds = None

    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as token_file:
            token_file.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def _decode_body(part: dict) -> str:
    """Decode a MIME part body from base64."""
    data = part.get("body", {}).get("data", "")
    if not data:
        return ""
    return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")


def _extract_text(payload: dict) -> str:
    """Recursively extract plain text from a Gmail message payload."""
    mime_type = payload.get("mimeType", "")

    if mime_type == "text/plain":
        return _decode_body(payload)

    if mime_type == "text/html":
        # Return HTML as fallback only if no plain text found
        return _decode_body(payload)

    parts = payload.get("parts", [])
    for part in parts:
        text = _extract_text(part)
        if text.strip():
            return text

    return ""


def _parse_message(msg: dict) -> dict:
    """Parse a raw Gmail message into a structured dict."""
    payload = msg.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}

    # Internal date is milliseconds since epoch
    internal_date = int(msg.get("internalDate", 0)) / 1000
    date = datetime.fromtimestamp(internal_date)

    body = _extract_text(payload)

    return {
        "id": msg["id"],
        "subject": headers.get("subject", ""),
        "sender": headers.get("from", ""),
        "date": date,
        "body": body[:8000],  # Cap at 8k chars to keep LLM calls manageable
        "snippet": msg.get("snippet", ""),
    }


def fetch_application_emails(
    credentials_path: str = "credentials.json",
    token_path: str = "token.json",
    max_results: int = 500,
    days_back: int = 730,  # 2 years
) -> Iterator[dict]:
    """
    Fetch emails that are likely job applications from the last `days_back` days.

    Yields parsed email dicts with keys:
        id, subject, sender, date, body, snippet
    """
    service = _get_gmail_service(credentials_path, token_path)

    since_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y/%m/%d")
    query = f"after:{since_date} ({APPLICATION_KEYWORDS})"

    page_token = None
    fetched = 0

    while fetched < max_results:
        batch_size = min(100, max_results - fetched)
        kwargs = {
            "userId": "me",
            "q": query,
            "maxResults": batch_size,
        }
        if page_token:
            kwargs["pageToken"] = page_token

        result = service.users().messages().list(**kwargs).execute()
        messages = result.get("messages", [])

        if not messages:
            break

        for msg_ref in messages:
            msg = (
                service.users()
                .messages()
                .get(userId="me", id=msg_ref["id"], format="full")
                .execute()
            )
            yield _parse_message(msg)
            fetched += 1

        page_token = result.get("nextPageToken")
        if not page_token:
            break
