"""
Configuration management for the AI Scrum Master Agent.
Loads settings from environment variables (via .env file).
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# Always load .env from the project root (two levels up from this file)
_project_root = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_project_root / ".env", override=True)


@dataclass
class Config:
    """Application configuration loaded from environment variables."""

    # Anthropic
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))

    # Google OAuth
    google_credentials_file: str = field(
        default_factory=lambda: os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    )
    google_token_file: str = field(
        default_factory=lambda: os.getenv("GOOGLE_TOKEN_FILE", "token.json")
    )

    # Scrum Master identity
    scrum_master_email: str = field(
        default_factory=lambda: os.getenv("SCRUM_MASTER_EMAIL", "scrummaster@company.com")
    )
    scrum_master_name: str = field(
        default_factory=lambda: os.getenv("SCRUM_MASTER_NAME", "AI Scrum Master")
    )

    # Standup schedule
    standup_time: str = field(default_factory=lambda: os.getenv("STANDUP_TIME", "09:30"))
    standup_duration_minutes: int = field(
        default_factory=lambda: int(os.getenv("STANDUP_DURATION_MINUTES", "15"))
    )

    # Calendar
    standup_keyword: str = field(
        default_factory=lambda: os.getenv("STANDUP_KEYWORD", "standup")
    )
    standup_calendar_id: str = field(
        default_factory=lambda: os.getenv("STANDUP_CALENDAR_ID", "primary")
    )

    # Email
    followup_email_subject_prefix: str = field(
        default_factory=lambda: os.getenv(
            "FOLLOWUP_EMAIL_SUBJECT_PREFIX", "[Standup Summary]"
        )
    )
    followup_recipients: List[str] = field(default_factory=list)

    # Team members fallback (if calendar attendees are unavailable)
    team_members: List[dict] = field(default_factory=list)

    def __post_init__(self):
        # Parse followup_recipients
        recipients_env = os.getenv("FOLLOWUP_RECIPIENTS", "")
        if recipients_env:
            self.followup_recipients = [
                r.strip() for r in recipients_env.split(",") if r.strip()
            ]

        # Parse team_members from "Name:email,Name:email" format
        team_env = os.getenv("TEAM_MEMBERS", "")
        if team_env:
            self.team_members = []
            for member_str in team_env.split(","):
                member_str = member_str.strip()
                if ":" in member_str:
                    name, email = member_str.split(":", 1)
                    self.team_members.append({
                        "name": name.strip(),
                        "email": email.strip(),
                    })

    def validate(self) -> List[str]:
        """Returns a list of configuration errors (empty = valid)."""
        errors = []
        if not self.anthropic_api_key:
            errors.append("ANTHROPIC_API_KEY is required")
        if not os.path.exists(self.google_credentials_file):
            errors.append(
                f"Google credentials file not found: {self.google_credentials_file}\n"
                "  Download from: Google Cloud Console > APIs & Services > Credentials"
            )
        return errors
