import os
from openai import AsyncOpenAI
from agents import set_default_openai_client
from typing import Dict, List, Optional

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from agents import function_tool

load_dotenv()

client = AsyncOpenAI(
    api_key=os.environ["AZURE_OPENAI_API_KEY"],      
    base_url=os.environ.get("AZURE_OPENAI_BASE_URL") 
)

set_default_openai_client(client)

SCOPES = ["https://www.googleapis.com/auth/calendar"]
CALENDAR_ID = os.getenv("GCAL_CALENDAR_ID")
CREDS_PATH = "secrets/credentials.json"
TOKEN_PATH = "secrets/token.json"

def _service():
    """
    Build an authenticated Google Calendar API client.

    - On first run, uses credentials.json to complete OAuth and writes token.json.
    - On later runs, reuses/refreshes token.json silently.
    """
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            # Refresh expired token
            creds.refresh(Request())
        else:
            # Run the local OAuth flow to obtain a new token
            flow = InstalledAppFlow.from_client_secrets_file(CREDS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)
        # Persist token for future runs
        with open(TOKEN_PATH, "w") as f:
            f.write(creds.to_json())

    return build("calendar", "v3", credentials=creds)


@function_tool
def list_events(time_min_iso: str, time_max_iso: str) -> List[Dict[str, str]]:
    """
    Tool: List events between time_min_iso and time_max_iso.

    - time_min_iso / time_max_iso are ISO 8601 strings, e.g. "2024-01-01T00:00:00Z"
    - Returns a list of dicts with: id, summary, start, end, location(optional).
    """
    svc = _service()
    resp = (
        svc.events()
        .list(
            calendarId=CALENDAR_ID,
            timeMin=time_min_iso,
            timeMax=time_max_iso,
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )
    events = []
    for ev in resp.get("items", []):
        events.append(
            {
                "id": ev.get("id"),
                "summary": ev.get("summary", ""),
                "start": ev["start"].get("dateTime") or ev["start"].get("date"),
                "end": ev["end"].get("dateTime") or ev["end"].get("date"),
                "location": ev.get("location", ""),
            }
        )
    return events


@function_tool
def create_event(
    summary: str,
    start_iso: str,
    end_iso: str,
    location: Optional[str] = None,
    description: Optional[str] = None,
    recurrence_rule: Optional[str] = None,
) -> Dict[str, str]:
    """
    Tool: Create a calendar event.

    - start_iso/end_iso must be dateTime strings (ideally with timezone),
      e.g. "2024-01-01T09:00:00+01:00".
    - Events are created in the Europe/Brussels time zone by default.
    - recurrence_rule is an optional RFC5545 RRULE string, e.g.:
        "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20250201T235959Z"
      If provided, a recurring event is created.

    Returns: {"id": <event_id>, "htmlLink": <web UI link>}
    """

    svc = _service()
    body = {
        "summary": summary,
        "start": {
            "dateTime": start_iso,
            "timeZone": "Europe/Brussels",
        },
        "end": {
            "dateTime": end_iso,
            "timeZone": "Europe/Brussels",
        },
    }
    if location:
        body["location"] = location
    if description:
        body["description"] = description
    if recurrence_rule:
        # Google Calendar expects a list of recurrence strings
        body["recurrence"] = [recurrence_rule]

    ev = svc.events().insert(calendarId=CALENDAR_ID, body=body).execute()
    return {"id": ev.get("id"), "htmlLink": ev.get("htmlLink", "")}

@function_tool
def delete_event(event_id: str) -> Dict[str, str]:
    """
    Tool: Delete a calendar event by its event_id.

    Returns:
        {"id": event_id, "status": "deleted"}
    """
    svc = _service()
    svc.events().delete(calendarId=CALENDAR_ID, eventId=event_id).execute()
    return {"id": event_id, "status": "deleted"}

@function_tool
def update_event(
    event_id: str,
    summary: Optional[str] = None,
    start_iso: Optional[str] = None,
    end_iso: Optional[str] = None,
    location: Optional[str] = None,
    description: Optional[str] = None,
    recurrence_rule: Optional[str] = None,
    time_zone: Optional[str] = None,
) -> Dict[str, str]:
    """
    Tool: Update a calendar event by its event_id.

    Any parameter left as None will be kept as-is.

    - start_iso/end_iso must be dateTime strings with timezone if provided.
    - recurrence_rule, if provided, replaces the existing recurrence rule.
      Use an empty string "" to clear recurrence.
    - time_zone, if provided, is applied to new start/end dateTimes.
    """
    svc = _service()
    ev = svc.events().get(calendarId=CALENDAR_ID, eventId=event_id).execute()

    if summary is not None:
        ev["summary"] = summary

    if start_iso is not None:
        # assume this is a dateTime event, not an all-day event
        ev.setdefault("start", {})
        ev["start"]["dateTime"] = start_iso
        # if "date" was present before, you could optionally delete it:
        ev["start"].pop("date", None)
        if time_zone is not None:
            ev["start"]["timeZone"] = time_zone

    if end_iso is not None:
        ev.setdefault("end", {})
        ev["end"]["dateTime"] = end_iso
        ev["end"].pop("date", None)
        if time_zone is not None:
            ev["start"]["timeZone"] = time_zone

    if location is not None:
        ev["location"] = location

    if description is not None:
        ev["description"] = description

    if recurrence_rule is not None:
        if recurrence_rule == "":
            # Clear recurrence
            ev["recurrence"] = []
        else:
            ev["recurrence"] = [recurrence_rule]

    # If no time_zone explicitly given but the event has none, you *can* default:
    if time_zone is None:
        tz = ev.get("start", {}).get("timeZone")
        if tz is None:
            # Default to Brussels if nothing is defined at all
            ev.setdefault("start", {})
            ev.setdefault("end", {})
            ev["start"].setdefault("timeZone", "Europe/Brussels")
            ev["end"].setdefault("timeZone", "Europe/Brussels")

    updated = svc.events().update(
        calendarId=CALENDAR_ID,
        eventId=event_id,
        body=ev,
    ).execute()

    return {"id": updated.get("id"), "htmlLink": updated.get("htmlLink", "")}
