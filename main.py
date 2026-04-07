#!/usr/bin/env python3
"""
AI Scrum Master Agent - Main entry point.

Modes:
  run         Run standup now (reads calendar, conducts standup, sends email)
  schedule    Schedule daily standup at the configured time
  demo        Run a demo standup with mock data (no Google auth required)

Usage:
  python main.py run
  python main.py schedule
  python main.py demo
"""

import sys
import argparse
from datetime import datetime

from rich.console import Console
from rich.panel import Panel

console = Console()


def run_standup() -> None:
    """Execute the full standup workflow: calendar → interview → email."""
    from scrum_master_agent.config import Config
    from scrum_master_agent.google_calendar import GoogleCalendarClient
    from scrum_master_agent.scrum_agent import ScrumMasterAgent
    from scrum_master_agent.email_sender import EmailSender
    from scrum_master_agent.models import MeetingInfo

    config = Config()

    # Validate configuration
    errors = config.validate()
    if errors:
        console.print("[bold red]Configuration errors:[/bold red]")
        for err in errors:
            console.print(f"  [red]✗[/red] {err}")
        sys.exit(1)

    # Initialize Google Calendar client
    calendar_client = GoogleCalendarClient(
        credentials_file=config.google_credentials_file,
        token_file=config.google_token_file,
    )

    # Fetch today's standup meeting
    console.print("[cyan]Checking Google Calendar for today's standup...[/cyan]")
    meeting = calendar_client.get_todays_standup(
        calendar_id=config.standup_calendar_id,
        standup_keyword=config.standup_keyword,
    )

    if meeting is None:
        console.print(
            f"[yellow]No standup meeting found today with keyword '{config.standup_keyword}'.[/yellow]"
        )
        console.print("[yellow]Using fallback team members from config.[/yellow]")
        # Create a minimal meeting info for the fallback case
        now = datetime.now()
        meeting = MeetingInfo(
            meeting_id="manual",
            title="Daily Standup",
            start_time=now,
            end_time=now.replace(
                minute=now.minute + config.standup_duration_minutes
            ),
            meet_link=None,
            attendees=[],
        )
        team_members = config.team_members
    else:
        console.print(f"[green]✓ Found meeting: {meeting.title}[/green]")
        if meeting.meet_link:
            console.print(f"  Meet link: {meeting.meet_link}")

        # Build team members list from calendar attendees
        team_members = []
        for attendee in meeting.attendees:
            email = attendee.get("email", "")
            # Skip the scrum master's own email and resource calendars
            if email and email != config.scrum_master_email and "calendar.google.com" not in email:
                name = attendee.get("displayName") or email.split("@")[0].title()
                team_members.append({"name": name, "email": email})

        # Fall back to config team members if attendee list is empty
        if not team_members:
            team_members = config.team_members

    if not team_members:
        console.print(
            "[bold red]No team members found. "
            "Set TEAM_MEMBERS in .env or ensure Google Calendar attendees are populated.[/bold red]"
        )
        sys.exit(1)

    console.print(
        f"[cyan]Team members: {', '.join(m['name'] for m in team_members)}[/cyan]"
    )

    # Run the standup interviews
    agent = ScrumMasterAgent(api_key=config.anthropic_api_key)
    summary = agent.conduct_standup(meeting=meeting, team_members=team_members)

    # Display the summary on screen
    agent.display_summary(summary)

    # Send follow-up email
    if config.followup_recipients:
        console.print(
            f"\n[cyan]Sending follow-up email to: "
            f"{', '.join(config.followup_recipients)}...[/cyan]"
        )
        creds = calendar_client.get_credentials()
        sender = EmailSender(
            credentials=creds,
            sender_email=config.scrum_master_email,
            sender_name=config.scrum_master_name,
        )
        success = sender.send_followup_email(
            summary=summary,
            recipients=config.followup_recipients,
            subject_prefix=config.followup_email_subject_prefix,
        )
        if success:
            console.print("[bold green]✓ Follow-up email sent successfully![/bold green]")
        else:
            console.print("[bold red]✗ Failed to send follow-up email.[/bold red]")
    else:
        console.print(
            "[yellow]No FOLLOWUP_RECIPIENTS configured — skipping email.[/yellow]"
        )


def run_scheduler() -> None:
    """Schedule the standup to run daily at the configured time."""
    import schedule
    import time
    from scrum_master_agent.config import Config

    config = Config()
    standup_time = config.standup_time

    console.print(
        Panel.fit(
            f"[bold blue]AI Scrum Master Scheduler[/bold blue]\n"
            f"Standup scheduled daily at: [bold green]{standup_time}[/bold green]\n"
            f"Press Ctrl+C to stop.",
            border_style="blue",
        )
    )

    def job():
        console.print(
            f"\n[bold cyan]{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} "
            f"- Running scheduled standup...[/bold cyan]"
        )
        try:
            run_standup()
        except Exception as e:
            console.print(f"[bold red]Standup failed: {e}[/bold red]")

    schedule.every().day.at(standup_time).do(job)

    while True:
        schedule.run_pending()
        time.sleep(30)


def run_demo() -> None:
    """
    Run a demo standup with mock data — no Google credentials required.
    Great for testing the agent's conversation flow and email formatting.
    """
    from datetime import datetime, timedelta
    from scrum_master_agent.config import Config
    from scrum_master_agent.scrum_agent import ScrumMasterAgent
    from scrum_master_agent.email_sender import EmailSender
    from scrum_master_agent.models import MeetingInfo, TeamMemberUpdate, BlockerItem, StandupSummary

    config = Config()

    if not config.anthropic_api_key:
        console.print("[bold red]ANTHROPIC_API_KEY is required even for demo mode.[/bold red]")
        sys.exit(1)

    console.print(
        Panel.fit(
            "[bold blue]AI Scrum Master - Demo Mode[/bold blue]\n"
            "Using mock Google Calendar data. No Google auth required.\n"
            "The agent will conduct a real interactive standup via CLI.",
            border_style="blue",
        )
    )

    # Create a mock meeting
    now = datetime.now()
    meeting = MeetingInfo(
        meeting_id="demo-001",
        title="Daily Standup",
        start_time=now,
        end_time=now + timedelta(minutes=15),
        meet_link="https://meet.google.com/demo-link",
        attendees=[
            {"email": "alice@demo.com", "displayName": "Alice"},
            {"email": "bob@demo.com", "displayName": "Bob"},
        ],
    )

    team_members = [
        {"name": "Alice", "email": "alice@demo.com"},
        {"name": "Bob", "email": "bob@demo.com"},
    ]

    agent = ScrumMasterAgent(api_key=config.anthropic_api_key)
    summary = agent.conduct_standup(meeting=meeting, team_members=team_members)
    agent.display_summary(summary)

    # Show what the email would look like (print HTML to file)
    from scrum_master_agent.email_sender import EmailSender as ES

    class MockEmailSender(ES):
        """Email sender that writes to a file instead of sending."""
        def send_followup_email(self, summary, recipients, subject_prefix="[Standup Summary]"):
            html = self._build_html_email(summary)
            output_file = "demo_email_preview.html"
            with open(output_file, "w") as f:
                f.write(html)
            console.print(
                f"\n[green]✓ Demo email preview saved to: [bold]{output_file}[/bold][/green]"
            )
            return True

    # Need a mock credentials object for demo
    class MockCreds:
        pass

    mock_sender = MockEmailSender(
        credentials=MockCreds(),
        sender_email=config.scrum_master_email,
        sender_name=config.scrum_master_name,
    )
    mock_sender.send_followup_email(
        summary=summary,
        recipients=["demo@example.com"],
    )


def main():
    parser = argparse.ArgumentParser(
        description="AI Scrum Master Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "mode",
        nargs="?",
        default="demo",
        choices=["run", "schedule", "demo"],
        help="Operation mode (default: demo)",
    )
    args = parser.parse_args()

    if args.mode == "run":
        run_standup()
    elif args.mode == "schedule":
        run_scheduler()
    elif args.mode == "demo":
        run_demo()


if __name__ == "__main__":
    main()
