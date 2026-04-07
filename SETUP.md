# AI Scrum Master Agent — Setup Guide

## Overview

This agent automates your daily standup by:
1. **Reading Google Calendar** to find today's standup meeting and attendee list
2. **Conducting interactive standup** via CLI — Claude (claude-opus-4-6) interviews each team member, asking about progress, plans, and blockers
3. **Generating a summary** with Claude's adaptive thinking
4. **Sending a follow-up email** via Gmail with a formatted report including a blockers table

---

## Architecture

```
Google Calendar API
        │
        ▼
   MeetingInfo ──► Attendee List
                        │
                        ▼
             ScrumMasterAgent (Claude claude-opus-4-6)
             ┌─────────────────────────────────┐
             │  _interview_team_member()        │
             │    • Claude asks about progress  │
             │    • Claude asks about plans     │
             │    • Claude probes blockers      │
             │      - Description               │
             │      - Owner                     │
             │      - Impact                    │
             │      - Next Steps                │
             │      - Target ETA               │
             └─────────────────────────────────┘
                        │
                        ▼
              StandupSummary (structured)
                        │
                        ▼
              EmailSender (Gmail API)
              ┌─────────────────────────────────┐
              │  HTML email with:                │
              │  • Meeting link                  │
              │  • Overall progress summary      │
              │  • Individual updates            │
              │  • Blockers table                │
              └─────────────────────────────────┘
```

---

## Prerequisites

- Python 3.9+
- Anthropic API key
- Google Cloud project with Calendar API + Gmail API enabled

---

## Installation

```bash
git clone <repo>
cd ClaudePractice
pip install -r requirements.txt
cp .env.example .env
```

---

## Google Cloud Setup

### 1. Create a Google Cloud Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (e.g., "AI Scrum Master")

### 2. Enable APIs

In **APIs & Services > Library**, enable:
- **Google Calendar API**
- **Gmail API**

### 3. Create OAuth 2.0 Credentials

1. Go to **APIs & Services > Credentials**
2. Click **Create Credentials > OAuth client ID**
3. Application type: **Desktop app**
4. Download the JSON file and save as `credentials.json` in the project root

### 4. Configure OAuth Consent Screen

1. Go to **OAuth consent screen**
2. Set User Type to **Internal** (for Workspace) or **External**
3. Add scopes:
   - `https://www.googleapis.com/auth/calendar.readonly`
   - `https://www.googleapis.com/auth/gmail.send`

---

## Configuration

Edit `.env` with your settings:

```bash
# Required
ANTHROPIC_API_KEY=sk-ant-...
SCRUM_MASTER_EMAIL=you@company.com

# Google Calendar: keyword to match standup meeting titles
STANDUP_KEYWORD=standup          # matches "Daily Standup", "Team Standup", etc.

# Email recipients (comma-separated)
FOLLOWUP_RECIPIENTS=team@company.com,manager@company.com

# Fallback team members if calendar attendees unavailable
TEAM_MEMBERS=Alice:alice@co.com,Bob:bob@co.com

# Schedule (24-hour HH:MM)
STANDUP_TIME=09:30
```

---

## Usage

### Demo Mode (no Google auth needed)
```bash
python main.py demo
```
Runs a real interactive standup with Claude, saves email preview to `demo_email_preview.html`.

### Run Standup Now
```bash
python main.py run
```
Reads Google Calendar, conducts standup, sends email.

### Schedule Daily Standup
```bash
python main.py schedule
```
Keeps running in the background, triggers standup at `STANDUP_TIME` daily.

---

## How the Standup Works

When a team member's turn comes:

```
Scrum Master: Good morning, Alice! Let's check in on your standup.
              What progress did you make today?

Alice: I finished the authentication module and deployed to staging.

Scrum Master: Great work! Any remaining issues with the deployment?
              What are you planning to work on tomorrow?

Alice: Tomorrow I'll start on the payment integration. 
       Oh, and we're blocked on the Stripe API keys.

Scrum Master: Got it. For the Stripe API key blocker:
              - Who owns resolving this?
              - What's the impact on the project?
              - What are the next steps?
              - What's your target ETA?
```

Claude intelligently probes until all 5 blocker fields are collected.

---

## Email Output

The follow-up email contains:

| Section | Content |
|---------|---------|
| Header | Meeting name, date, participants, Meet link |
| Overall Summary | Claude-generated 3-5 sentence summary |
| Individual Updates | Progress, tomorrow's plan, blockers per person |
| Blockers Table | Issue · Owner · Impact · Next Steps · ETA |

---

## Blocker Format

Each blocker is tracked with:

| Field | Description |
|-------|-------------|
| Issue Description | What exactly is the problem? |
| Owner | Who is responsible for resolving it? |
| Impact | How does this affect team/project/timeline? |
| Next Steps | Specific actions to resolve |
| Target ETA | Expected resolution date/timeframe |
