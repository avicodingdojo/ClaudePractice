"""
Gmail-based email sender for standup follow-up emails.

Sends a formatted HTML email after each standup containing:
- Meeting details and Google Meet link
- Overall progress summary
- Individual team member updates
- Blockers table (description, owner, impact, next steps, ETA)
"""

import base64
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .models import BlockerItem, StandupSummary, TeamMemberUpdate


class EmailSender:
    """Sends standup follow-up emails via Gmail API."""

    def __init__(self, credentials: Credentials, sender_email: str, sender_name: str):
        self.credentials = credentials
        self.sender_email = sender_email
        self.sender_name = sender_name
        self._service = None

    def _get_service(self):
        if self._service is None:
            self._service = build("gmail", "v1", credentials=self.credentials)
        return self._service

    def send_followup_email(
        self,
        summary: StandupSummary,
        recipients: List[str],
        subject_prefix: str = "[Standup Summary]",
    ) -> bool:
        """
        Send the standup follow-up email to the specified recipients.

        Args:
            summary: The complete standup summary
            recipients: List of recipient email addresses
            subject_prefix: Prefix for the email subject

        Returns:
            True if sent successfully, False otherwise
        """
        subject = f"{subject_prefix} {summary.meeting_title} - {summary.meeting_date}"
        html_body = self._build_html_email(summary)
        text_body = self._build_text_email(summary)

        message = self._create_message(
            to=", ".join(recipients),
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

        try:
            service = self._get_service()
            service.users().messages().send(
                userId="me", body=message
            ).execute()
            return True
        except HttpError as e:
            raise RuntimeError(f"Failed to send email: {e}")

    def _create_message(
        self, to: str, subject: str, html_body: str, text_body: str
    ) -> dict:
        """Create the Gmail API message payload."""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{self.sender_name} <{self.sender_email}>"
        msg["To"] = to

        # Attach plain text first, then HTML (email clients prefer the last part)
        msg.attach(MIMEText(text_body, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        return {"raw": encoded}

    def _build_html_email(self, summary: StandupSummary) -> str:
        """Build the full HTML email body."""
        meet_link_html = ""
        if summary.meet_link:
            meet_link_html = f"""
            <p><strong>Meeting Link:</strong>
            <a href="{summary.meet_link}">{summary.meet_link}</a></p>"""

        # Build individual updates section
        updates_html = self._build_updates_html(summary.participants)

        # Build blockers table section
        all_blockers = summary.get_all_blockers()
        blockers_html = self._build_blockers_html(all_blockers)

        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 900px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            background: white;
            border-radius: 8px;
            padding: 30px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        .header {{
            border-bottom: 3px solid #2196F3;
            padding-bottom: 15px;
            margin-bottom: 25px;
        }}
        .header h1 {{
            color: #2196F3;
            margin: 0 0 5px 0;
            font-size: 24px;
        }}
        .header p {{
            color: #666;
            margin: 3px 0;
        }}
        .section {{
            margin-bottom: 30px;
        }}
        .section h2 {{
            color: #333;
            border-left: 4px solid #2196F3;
            padding-left: 10px;
            font-size: 18px;
        }}
        .summary-box {{
            background: #e3f2fd;
            border-left: 4px solid #2196F3;
            padding: 15px;
            border-radius: 4px;
            margin: 15px 0;
        }}
        .member-card {{
            border: 1px solid #e0e0e0;
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 15px;
        }}
        .member-card h3 {{
            margin: 0 0 10px 0;
            color: #1565C0;
            font-size: 16px;
        }}
        .update-item {{
            margin: 8px 0;
            padding-left: 10px;
        }}
        .update-label {{
            font-weight: bold;
            color: #555;
        }}
        .progress-label {{ color: #2e7d32; }}
        .plan-label {{ color: #e65100; }}
        .blocker-label {{ color: #c62828; }}
        .blocker-badge {{
            display: inline-block;
            background: #ffebee;
            color: #c62828;
            border-radius: 12px;
            padding: 2px 10px;
            font-size: 12px;
            font-weight: bold;
            margin-left: 8px;
        }}
        .no-blockers {{
            color: #2e7d32;
            font-style: italic;
            font-size: 13px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 10px;
            font-size: 14px;
        }}
        th {{
            background-color: #2196F3;
            color: white;
            padding: 10px 8px;
            text-align: left;
            font-weight: 600;
        }}
        td {{
            padding: 9px 8px;
            border-bottom: 1px solid #e0e0e0;
            vertical-align: top;
        }}
        tr:nth-child(even) {{ background-color: #f9f9f9; }}
        tr:hover {{ background-color: #fff3e0; }}
        .no-blockers-notice {{
            background: #e8f5e9;
            border: 1px solid #a5d6a7;
            border-radius: 6px;
            padding: 12px;
            color: #2e7d32;
            text-align: center;
        }}
        .footer {{
            border-top: 1px solid #e0e0e0;
            padding-top: 15px;
            color: #999;
            font-size: 12px;
            text-align: center;
        }}
        .impact-high {{ color: #c62828; font-weight: bold; }}
        .impact-medium {{ color: #e65100; }}
        .impact-low {{ color: #2e7d32; }}
    </style>
</head>
<body>
<div class="container">

    <div class="header">
        <h1>&#x1F4CB; Daily Standup Summary</h1>
        <p><strong>{summary.meeting_title}</strong> &bull; {summary.meeting_date}</p>
        <p>Participants: {', '.join(p.name for p in summary.participants)}</p>
        {meet_link_html}
    </div>

    <div class="section">
        <h2>&#x1F4CA; Overall Progress Summary</h2>
        <div class="summary-box">
            {summary.overall_progress_summary}
        </div>
    </div>

    <div class="section">
        <h2>&#x1F465; Individual Updates</h2>
        {updates_html}
    </div>

    <div class="section">
        <h2>&#x26A0;&#xFE0F; Blockers & Impediments</h2>
        {blockers_html}
    </div>

    <div class="footer">
        <p>Generated by AI Scrum Master &bull; {summary.generated_at.strftime('%Y-%m-%d %H:%M') if summary.generated_at else ''}</p>
        <p>This is an automated summary. Please reply to this email with any corrections.</p>
    </div>

</div>
</body>
</html>"""

    def _build_updates_html(self, participants: List[TeamMemberUpdate]) -> str:
        """Build HTML for individual team member updates."""
        cards = []
        for member in participants:
            blocker_count = len(member.blockers)
            blocker_badge = (
                f'<span class="blocker-badge">{blocker_count} blocker{"s" if blocker_count != 1 else ""}</span>'
                if blocker_count > 0
                else ""
            )

            blockers_content = ""
            if member.blockers:
                blocker_items = "".join(
                    f"<li><strong>{b.issue_description}</strong> "
                    f"(Owner: {b.owner} | ETA: {b.target_eta})</li>"
                    for b in member.blockers
                )
                blockers_content = f"""
                <div class="update-item">
                    <span class="update-label blocker-label">&#x1F6A7; Blockers:</span>
                    <ul style="margin: 5px 0; padding-left: 20px;">{blocker_items}</ul>
                </div>"""
            else:
                blockers_content = """
                <div class="update-item">
                    <span class="no-blockers">&#x2705; No blockers</span>
                </div>"""

            cards.append(f"""
            <div class="member-card">
                <h3>&#x1F464; {member.name} {blocker_badge}</h3>
                <div class="update-item">
                    <span class="update-label progress-label">&#x2705; Today's Progress:</span>
                    <p style="margin: 4px 0 0 0;">{member.todays_progress}</p>
                </div>
                <div class="update-item">
                    <span class="update-label plan-label">&#x1F4CC; Tomorrow's Plan:</span>
                    <p style="margin: 4px 0 0 0;">{member.tomorrows_plan}</p>
                </div>
                {blockers_content}
            </div>""")

        return "\n".join(cards)

    def _build_blockers_html(self, blockers: List[BlockerItem]) -> str:
        """Build the HTML blockers table."""
        if not blockers:
            return """
            <div class="no-blockers-notice">
                &#x2705; <strong>No blockers reported!</strong>
                The team is moving forward without impediments.
            </div>"""

        rows = "".join(
            f"""<tr>
                <td><strong>{b.issue_description}</strong></td>
                <td>{b.owner}</td>
                <td>{b.impact}</td>
                <td>{b.next_steps}</td>
                <td><strong>{b.target_eta}</strong></td>
            </tr>"""
            for b in blockers
        )

        return f"""
        <table>
            <thead>
                <tr>
                    <th>&#x1F4CB; Issue Description</th>
                    <th>&#x1F464; Owner</th>
                    <th>&#x26A1; Impact</th>
                    <th>&#x1F527; Next Steps</th>
                    <th>&#x1F4C5; Target ETA</th>
                </tr>
            </thead>
            <tbody>
                {rows}
            </tbody>
        </table>"""

    def _build_text_email(self, summary: StandupSummary) -> str:
        """Build plain-text version of the email."""
        lines = [
            f"DAILY STANDUP SUMMARY",
            f"{'=' * 50}",
            f"Meeting: {summary.meeting_title}",
            f"Date: {summary.meeting_date}",
            f"Participants: {', '.join(p.name for p in summary.participants)}",
        ]

        if summary.meet_link:
            lines.append(f"Meet Link: {summary.meet_link}")

        lines += [
            "",
            "OVERALL PROGRESS SUMMARY",
            "-" * 30,
            summary.overall_progress_summary,
            "",
            "INDIVIDUAL UPDATES",
            "-" * 30,
        ]

        for member in summary.participants:
            lines += [
                f"\n{member.name}",
                f"  Today's Progress: {member.todays_progress}",
                f"  Tomorrow's Plan:  {member.tomorrows_plan}",
            ]
            if member.blockers:
                lines.append("  Blockers:")
                for b in member.blockers:
                    lines += [
                        f"    * Issue:      {b.issue_description}",
                        f"      Owner:      {b.owner}",
                        f"      Impact:     {b.impact}",
                        f"      Next Steps: {b.next_steps}",
                        f"      Target ETA: {b.target_eta}",
                    ]
            else:
                lines.append("  Blockers: None")

        all_blockers = summary.get_all_blockers()
        if all_blockers:
            lines += [
                "",
                "BLOCKERS & IMPEDIMENTS",
                "-" * 30,
            ]
            for i, b in enumerate(all_blockers, 1):
                lines += [
                    f"\n{i}. {b.issue_description}",
                    f"   Owner:      {b.owner}",
                    f"   Impact:     {b.impact}",
                    f"   Next Steps: {b.next_steps}",
                    f"   Target ETA: {b.target_eta}",
                ]
        else:
            lines += ["", "BLOCKERS: None reported - team is unblocked!"]

        lines += [
            "",
            "---",
            f"Generated by AI Scrum Master at {summary.generated_at.strftime('%Y-%m-%d %H:%M') if summary.generated_at else ''}",
        ]

        return "\n".join(lines)
