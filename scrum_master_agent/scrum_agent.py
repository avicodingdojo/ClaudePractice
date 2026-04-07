"""
Claude-powered AI Scrum Master Agent.

Uses Claude claude-opus-4-6 with adaptive thinking to:
1. Conduct interactive standup interviews with team members
2. Extract structured updates: progress, plans, and blockers
3. Generate executive summaries of the standup
"""

import json
import re
from typing import List, Optional

import anthropic
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.text import Text

from .models import BlockerItem, MeetingInfo, StandupSummary, TeamMemberUpdate

console = Console()


SYSTEM_PROMPT = """You are an experienced AI Scrum Master conducting a daily standup meeting.
Your role is to efficiently gather structured information from each team member.

For each team member you must collect:
1. TODAY'S PROGRESS: What did they accomplish today?
2. TOMORROW'S PLAN: What will they work on tomorrow?
3. BLOCKERS: Any impediments, blockers, or issues that need attention.
   For each blocker, gather:
   - Issue description: What exactly is the problem?
   - Owner: Who is responsible for resolving it?
   - Impact: How does this affect the team/project/timeline?
   - Next steps: What actions need to be taken?
   - Target ETA: When should this be resolved?

Guidelines:
- Be concise and professional
- Ask follow-up questions if answers are vague
- If someone says "no blockers", confirm and move on
- For blockers, probe for all 5 required fields
- Keep the conversation focused and time-efficient
- Speak in a warm but professional tone
"""


EXTRACTION_SYSTEM_PROMPT = """You are a data extraction assistant. Your job is to parse
standup conversation history and extract structured data in JSON format.

Always return valid JSON. If information is missing, use empty string "".
"""


class ScrumMasterAgent:
    """AI Scrum Master that conducts standup meetings and collects updates."""

    def __init__(self, api_key: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = "claude-opus-4-6"

    def conduct_standup(
        self,
        meeting: MeetingInfo,
        team_members: List[dict],
    ) -> StandupSummary:
        """
        Conduct a full standup session for all team members.

        Args:
            meeting: Information about the standup meeting from Google Calendar
            team_members: List of dicts with 'name' and 'email' keys

        Returns:
            StandupSummary with all collected updates
        """
        console.print()
        console.print(
            Panel.fit(
                f"[bold blue]AI Scrum Master - Daily Standup[/bold blue]\n"
                f"Meeting: {meeting.title}\n"
                f"Date: {meeting.start_time.strftime('%B %d, %Y')}\n"
                f"Time: {meeting.start_time.strftime('%I:%M %p')} - "
                f"{meeting.end_time.strftime('%I:%M %p')}"
                + (f"\nMeet Link: {meeting.meet_link}" if meeting.meet_link else ""),
                border_style="blue",
            )
        )
        console.print()

        updates: List[TeamMemberUpdate] = []

        for idx, member in enumerate(team_members):
            console.print(
                f"[bold green]({idx + 1}/{len(team_members)}) "
                f"Checking in with: {member['name']}[/bold green]"
            )
            update = self._interview_team_member(member["name"], member["email"])
            updates.append(update)
            console.print()

        console.print("[bold yellow]Generating standup summary...[/bold yellow]")
        summary = self._generate_summary(meeting, updates)
        console.print("[bold green]Standup complete![/bold green]")

        return summary

    def _interview_team_member(self, name: str, email: str) -> TeamMemberUpdate:
        """
        Conduct an interactive standup interview with one team member via CLI.
        Claude orchestrates the conversation, asking clarifying questions as needed.
        """
        conversation_history = []

        # Claude opens the conversation
        opening = self._claude_speak(
            conversation_history,
            f"Start the standup check-in for team member named {name}. "
            "Greet them briefly and ask about their progress today.",
        )
        console.print(f"\n[bold cyan]Scrum Master:[/bold cyan] {opening}")
        conversation_history.append({"role": "assistant", "content": opening})

        # Collect all 3 standup items through conversation
        phases = [
            ("progress", "today's progress"),
            ("plan", "tomorrow's plan"),
            ("blockers", "blockers or impediments"),
        ]

        for phase, phase_label in phases:
            while True:
                # Get team member's response
                user_input = Prompt.ask(f"\n[bold white]{name}[/bold white]")
                conversation_history.append({"role": "user", "content": user_input})

                # Claude decides what to ask next
                next_prompt = self._build_phase_prompt(phase, phase_label, conversation_history)
                claude_response = self._claude_speak(conversation_history, next_prompt)
                conversation_history.append(
                    {"role": "assistant", "content": claude_response}
                )
                console.print(f"\n[bold cyan]Scrum Master:[/bold cyan] {claude_response}")

                # Check if we have enough info to move on
                if self._is_phase_complete(phase, conversation_history):
                    break

        # Final acknowledgment from Claude
        closing = self._claude_speak(
            conversation_history,
            "Give a brief, professional closing to this team member's standup check-in.",
        )
        console.print(f"\n[bold cyan]Scrum Master:[/bold cyan] {closing}")

        # Extract structured data from the conversation
        return self._extract_update(name, email, conversation_history)

    def _claude_speak(
        self, history: List[dict], instruction: str
    ) -> str:
        """
        Get Claude's next response in the standup conversation.
        Uses adaptive thinking for nuanced conversation management.
        """
        messages = list(history) + [
            {
                "role": "user",
                "content": f"[SYSTEM INSTRUCTION - not visible to team member]: {instruction}",
            }
        ]

        with self.client.messages.stream(
            model=self.model,
            max_tokens=512,
            thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT,
            messages=messages,
        ) as stream:
            final = stream.get_final_message()

        for block in final.content:
            if block.type == "text":
                return block.text.strip()
        return ""

    def _build_phase_prompt(
        self, phase: str, phase_label: str, history: List[dict]
    ) -> str:
        """Build the instruction prompt for Claude based on current conversation phase."""
        if phase == "blockers":
            return (
                "The team member has responded. Evaluate if they have shared their "
                f"{phase_label} clearly. If they mentioned blockers, ensure you have: "
                "issue description, owner, impact, next steps, and target ETA for each. "
                "Ask follow-up questions if any of these are missing. "
                "If they have no blockers or all blocker details are collected, "
                "wrap up by thanking them."
            )
        return (
            f"The team member has responded about their {phase_label}. "
            "If the answer is clear and complete, acknowledge it briefly and "
            f"ask about the next standup item. If vague, ask one clarifying question."
        )

    def _is_phase_complete(self, phase: str, history: List[dict]) -> bool:
        """
        Ask Claude whether we have sufficient information for the current phase.
        Returns True when ready to proceed.
        """
        assessment = self._quick_assess(
            history,
            f"Based on this conversation so far, do we have sufficient information "
            f"about the team member's {phase}? For blockers, check that each mentioned "
            f"blocker has: description, owner, impact, next steps, and ETA. "
            f"Reply with only 'YES' or 'NO'.",
        )
        return assessment.strip().upper().startswith("YES")

    def _quick_assess(self, history: List[dict], question: str) -> str:
        """Get a brief yes/no assessment from Claude."""
        response = self.client.messages.create(
            model=self.model,
            max_tokens=10,
            system="You are an assistant that answers assessment questions with only YES or NO.",
            messages=history + [{"role": "user", "content": question}],
        )
        for block in response.content:
            if block.type == "text":
                return block.text
        return "NO"

    def _extract_update(
        self, name: str, email: str, history: List[dict]
    ) -> TeamMemberUpdate:
        """
        Extract structured standup data from the conversation history using Claude.
        Returns a TeamMemberUpdate with progress, plan, and blockers.
        """
        conversation_text = "\n".join(
            f"{msg['role'].upper()}: {msg['content']}"
            for msg in history
            if not msg["content"].startswith("[SYSTEM INSTRUCTION")
        )

        extraction_prompt = f"""Extract structured standup data from this conversation with {name}.

Conversation:
{conversation_text}

Return a JSON object with this exact structure:
{{
    "todays_progress": "Summary of what {name} accomplished today",
    "tomorrows_plan": "Summary of what {name} plans to work on tomorrow",
    "blockers": [
        {{
            "issue_description": "Clear description of the blocker",
            "owner": "Name/team responsible for resolving",
            "impact": "How this impacts the team or project",
            "next_steps": "Specific actions to resolve the blocker",
            "target_eta": "Expected resolution date or timeframe"
        }}
    ]
}}

If there are no blockers, use an empty array [].
Return only valid JSON, no extra text."""

        response = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            thinking={"type": "adaptive"},
            system=EXTRACTION_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": extraction_prompt}],
        )

        raw_text = ""
        for block in response.content:
            if block.type == "text":
                raw_text = block.text.strip()
                break

        # Parse JSON, stripping markdown code fences if present
        json_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        json_text = re.sub(r"\s*```$", "", json_text).strip()

        try:
            data = json.loads(json_text)
        except json.JSONDecodeError:
            # Fallback: return minimal update
            data = {
                "todays_progress": "Update not captured - please review conversation",
                "tomorrows_plan": "Plan not captured - please review conversation",
                "blockers": [],
            }

        blockers = [
            BlockerItem(
                issue_description=b.get("issue_description", ""),
                owner=b.get("owner", name),
                impact=b.get("impact", ""),
                next_steps=b.get("next_steps", ""),
                target_eta=b.get("target_eta", "TBD"),
            )
            for b in data.get("blockers", [])
        ]

        return TeamMemberUpdate(
            name=name,
            email=email,
            todays_progress=data.get("todays_progress", ""),
            tomorrows_plan=data.get("tomorrows_plan", ""),
            blockers=blockers,
        )

    def _generate_summary(
        self, meeting: MeetingInfo, updates: List[TeamMemberUpdate]
    ) -> StandupSummary:
        """
        Use Claude to generate an executive summary of the entire standup.
        """
        updates_text = "\n\n".join(
            f"**{u.name}**\n"
            f"Progress: {u.todays_progress}\n"
            f"Tomorrow: {u.tomorrows_plan}\n"
            f"Blockers: "
            + (
                "\n".join(
                    f"  - {b.issue_description} (Owner: {b.owner}, Impact: {b.impact}, "
                    f"Next Steps: {b.next_steps}, ETA: {b.target_eta})"
                    for b in u.blockers
                )
                if u.blockers
                else "None"
            )
            for u in updates
        )

        summary_prompt = f"""You are summarizing a daily standup meeting.

Meeting: {meeting.title}
Date: {meeting.start_time.strftime('%B %d, %Y')}
Participants: {', '.join(u.name for u in updates)}

Individual Updates:
{updates_text}

Write a concise executive summary (3-5 sentences) covering:
1. Overall team progress and momentum
2. Key themes from what was accomplished
3. Priorities for tomorrow
4. Risk areas based on blockers

Return ONLY the summary text, no headers or formatting."""

        with self.client.messages.stream(
            model=self.model,
            max_tokens=512,
            thinking={"type": "adaptive"},
            messages=[{"role": "user", "content": summary_prompt}],
        ) as stream:
            final = stream.get_final_message()

        overall_summary = ""
        for block in final.content:
            if block.type == "text":
                overall_summary = block.text.strip()
                break

        # Collect all unique blockers across the team
        all_blockers: List[BlockerItem] = []
        seen_issues = set()
        for update in updates:
            for blocker in update.blockers:
                key = blocker.issue_description.lower().strip()
                if key not in seen_issues:
                    seen_issues.add(key)
                    all_blockers.append(blocker)

        return StandupSummary(
            meeting_date=meeting.start_time.strftime("%B %d, %Y"),
            meeting_title=meeting.title,
            meet_link=meeting.meet_link,
            participants=updates,
            overall_progress_summary=overall_summary,
            blocker_summary=all_blockers,
        )

    def display_summary(self, summary: StandupSummary) -> None:
        """Print a formatted summary to the console."""
        console.print()
        console.print(
            Panel.fit(
                f"[bold blue]Standup Summary - {summary.meeting_date}[/bold blue]",
                border_style="blue",
            )
        )

        console.print(
            Panel(
                summary.overall_progress_summary,
                title="[bold]Overall Progress[/bold]",
                border_style="green",
            )
        )

        for update in summary.participants:
            console.print(f"\n[bold cyan]{update.name}[/bold cyan]")
            console.print(f"  [green]Progress:[/green] {update.todays_progress}")
            console.print(f"  [yellow]Tomorrow:[/yellow] {update.tomorrows_plan}")
            if update.blockers:
                console.print(f"  [red]Blockers:[/red]")
                for b in update.blockers:
                    console.print(f"    • {b.issue_description}")
                    console.print(f"      Owner: {b.owner} | ETA: {b.target_eta}")

        if summary.blocker_summary:
            console.print(
                f"\n[bold red]Total Blockers: {len(summary.blocker_summary)}[/bold red]"
            )
            for i, b in enumerate(summary.blocker_summary, 1):
                console.print(
                    f"  {i}. [red]{b.issue_description}[/red] → {b.owner} (ETA: {b.target_eta})"
                )
