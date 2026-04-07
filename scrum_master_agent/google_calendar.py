"""
Google Calendar integration for the AI Scrum Master Agent.

Handles:
- OAuth2 authentication with Google Calendar API
- Fetching today's standup meetings
- Extracting meeting info (attendees, Google Meet links, times)
"""

import os
import pickle
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .models import MeetingInfo

# Google Calendar API scopes required
SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


class GoogleCalendarClient:
    """Client for interacting with Google Calendar API."""

    def __init__(self, credentials_file: str, token_file: str):
        self.credentials_file = credentials_file
        self.token_file = token_file
        self._service = None
        self._creds = None

    def _authenticate(self) -> Credentials:
        """Authenticate with Google OAuth2 and return credentials."""
        creds = None

        # Load saved token if available
        if os.path.exists(self.token_file):
            with open(self.token_file, "rb") as token:
                creds = pickle.load(token)

        # Refresh or re-authenticate if needed
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_file):
                    raise FileNotFoundError(
                        f"Google credentials file not found: {self.credentials_file}\n"
                        "Download it from Google Cloud Console > APIs & Services > Credentials"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_file, SCOPES
                )
                creds = flow.run_local_server(port=0)

            # Save the token for future runs
            with open(self.token_file, "wb") as token:
                pickle.dump(creds, token)

        return creds

    def get_service(self):
        """Get authenticated Google Calendar service."""
        if self._service is None:
            self._creds = self._authenticate()
            self._service = build("calendar", "v3", credentials=self._creds)
        return self._service

    def get_credentials(self) -> Credentials:
        """Get OAuth credentials (for Gmail API reuse)."""
        if self._creds is None:
            self._creds = self._authenticate()
        return self._creds

    def get_todays_standup(
        self,
        calendar_id: str = "primary",
        standup_keyword: str = "standup",
        date: Optional[datetime] = None,
    ) -> Optional[MeetingInfo]:
        """
        Find today's standup meeting in Google Calendar.

        Searches for events containing the standup_keyword in the title.
        Returns the first match for today (or the provided date).
        """
        service = self.get_service()
        target_date = date or datetime.now()

        # Set search window for the entire day (in UTC)
        day_start = target_date.replace(
            hour=0, minute=0, second=0, microsecond=0
        ).astimezone(timezone.utc)
        day_end = day_start + timedelta(days=1)

        try:
            events_result = service.events().list(
                calendarId=calendar_id,
                timeMin=day_start.isoformat(),
                timeMax=day_end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
                q=standup_keyword,
            ).execute()
        except HttpError as e:
            raise RuntimeError(f"Failed to fetch calendar events: {e}")

        events = events_result.get("items", [])

        for event in events:
            title = event.get("summary", "")
            if standup_keyword.lower() in title.lower():
                return self._parse_event(event)

        return None

    def get_todays_meetings(
        self,
        calendar_id: str = "primary",
        date: Optional[datetime] = None,
    ) -> List[MeetingInfo]:
        """Get all meetings for today (or the provided date)."""
        service = self.get_service()
        target_date = date or datetime.now()

        day_start = target_date.replace(
            hour=0, minute=0, second=0, microsecond=0
        ).astimezone(timezone.utc)
        day_end = day_start + timedelta(days=1)

        try:
            events_result = service.events().list(
                calendarId=calendar_id,
                timeMin=day_start.isoformat(),
                timeMax=day_end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
            ).execute()
        except HttpError as e:
            raise RuntimeError(f"Failed to fetch calendar events: {e}")

        return [
            self._parse_event(event)
            for event in events_result.get("items", [])
        ]

    def _parse_event(self, event: dict) -> MeetingInfo:
        """Parse a Google Calendar event dict into a MeetingInfo object."""
        # Parse start/end times
        start_raw = event.get("start", {})
        end_raw = event.get("end", {})

        start_time = self._parse_datetime(start_raw)
        end_time = self._parse_datetime(end_raw)

        # Extract Google Meet link from conferenceData or location
        meet_link = self._extract_meet_link(event)

        # Extract attendees
        attendees = []
        for attendee in event.get("attendees", []):
            attendees.append({
                "email": attendee.get("email", ""),
                "displayName": attendee.get("displayName", ""),
                "responseStatus": attendee.get("responseStatus", ""),
                "self": attendee.get("self", False),
                "organizer": attendee.get("organizer", False),
            })

        # Get organizer
        organizer = event.get("organizer", {})
        organizer_email = organizer.get("email")

        return MeetingInfo(
            meeting_id=event.get("id", ""),
            title=event.get("summary", "Daily Standup"),
            start_time=start_time,
            end_time=end_time,
            meet_link=meet_link,
            attendees=attendees,
            organizer_email=organizer_email,
        )

    def _parse_datetime(self, dt_dict: dict) -> datetime:
        """Parse a Google Calendar datetime dict."""
        if "dateTime" in dt_dict:
            dt_str = dt_dict["dateTime"]
            # Handle both Z suffix and +00:00 offset
            if dt_str.endswith("Z"):
                dt_str = dt_str[:-1] + "+00:00"
            return datetime.fromisoformat(dt_str)
        elif "date" in dt_dict:
            # All-day event
            date_str = dt_dict["date"]
            return datetime.fromisoformat(date_str)
        return datetime.now()

    def _extract_meet_link(self, event: dict) -> Optional[str]:
        """Extract Google Meet link from event."""
        # Check conferenceData first (most reliable)
        conf_data = event.get("conferenceData", {})
        for entry_point in conf_data.get("entryPoints", []):
            if entry_point.get("entryPointType") == "video":
                return entry_point.get("uri")

        # Fall back to location field
        location = event.get("location", "")
        if "meet.google.com" in location:
            return location

        # Check description for Meet links
        description = event.get("description", "")
        if "meet.google.com" in description:
            for word in description.split():
                if "meet.google.com" in word:
                    return word.strip("()")

        return None
