"""
Data models for the AI Scrum Master Agent.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class BlockerItem:
    """Represents a blocker identified during standup."""
    issue_description: str
    owner: str
    impact: str
    next_steps: str
    target_eta: str

    def to_dict(self) -> dict:
        return {
            "issue_description": self.issue_description,
            "owner": self.owner,
            "impact": self.impact,
            "next_steps": self.next_steps,
            "target_eta": self.target_eta,
        }

    def to_html_row(self) -> str:
        return f"""
        <tr>
            <td style="padding: 8px; border: 1px solid #ddd;">{self.issue_description}</td>
            <td style="padding: 8px; border: 1px solid #ddd;">{self.owner}</td>
            <td style="padding: 8px; border: 1px solid #ddd;">{self.impact}</td>
            <td style="padding: 8px; border: 1px solid #ddd;">{self.next_steps}</td>
            <td style="padding: 8px; border: 1px solid #ddd;">{self.target_eta}</td>
        </tr>"""


@dataclass
class TeamMemberUpdate:
    """Standup update from a single team member."""
    name: str
    email: str
    todays_progress: str
    tomorrows_plan: str
    blockers: List[BlockerItem] = field(default_factory=list)
    timestamp: Optional[datetime] = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()

    def has_blockers(self) -> bool:
        return len(self.blockers) > 0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "email": self.email,
            "todays_progress": self.todays_progress,
            "tomorrows_plan": self.tomorrows_plan,
            "blockers": [b.to_dict() for b in self.blockers],
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }


@dataclass
class MeetingInfo:
    """Information about a Google Calendar meeting."""
    meeting_id: str
    title: str
    start_time: datetime
    end_time: datetime
    meet_link: Optional[str] = None
    attendees: List[dict] = field(default_factory=list)
    organizer_email: Optional[str] = None

    def get_attendee_emails(self) -> List[str]:
        return [a.get("email", "") for a in self.attendees if a.get("email")]

    def get_attendee_names(self) -> List[str]:
        return [
            a.get("displayName") or a.get("email", "").split("@")[0]
            for a in self.attendees
            if a.get("email")
        ]


@dataclass
class StandupSummary:
    """Complete standup summary for the day."""
    meeting_date: str
    meeting_title: str
    meet_link: Optional[str]
    participants: List[TeamMemberUpdate]
    overall_progress_summary: str = ""
    blocker_summary: List[BlockerItem] = field(default_factory=list)
    generated_at: Optional[datetime] = None

    def __post_init__(self):
        if self.generated_at is None:
            self.generated_at = datetime.now()

    def get_all_blockers(self) -> List[BlockerItem]:
        """Collect blockers from all participants."""
        all_blockers = list(self.blocker_summary)
        for p in self.participants:
            all_blockers.extend(p.blockers)
        # Deduplicate by issue description
        seen = set()
        unique = []
        for b in all_blockers:
            key = b.issue_description.lower().strip()
            if key not in seen:
                seen.add(key)
                unique.append(b)
        return unique

    def participants_with_blockers(self) -> List[TeamMemberUpdate]:
        return [p for p in self.participants if p.has_blockers()]

    def to_dict(self) -> dict:
        return {
            "meeting_date": self.meeting_date,
            "meeting_title": self.meeting_title,
            "meet_link": self.meet_link,
            "overall_progress_summary": self.overall_progress_summary,
            "participants": [p.to_dict() for p in self.participants],
            "all_blockers": [b.to_dict() for b in self.get_all_blockers()],
            "generated_at": self.generated_at.isoformat() if self.generated_at else None,
        }
