from pathlib import Path
from typing import Optional
from datetime import datetime

from dotenv import load_dotenv
from agents import (
    Agent,
    AgentBase,
    RunContextWrapper, 
    function_tool,
)

from timetable_extraction_agent import TimetableExtractionAgent
from conflict_check_agent import ConflictCheckAgent
from google_calendar_tools import list_events, create_event, delete_event, update_event
from datamodels import AppContext, ExtractedTimetable, ConflictCheckResult

load_dotenv()



def pick_latest_upload(uploads_dir: str) -> Optional[str]:
    """
    Utility function used by the Streamlit app.

    Given an uploads directory, find the most recently modified image file and
    return its path as a string. Returns None if no image is present.
    """
    p = Path(uploads_dir)
    if not p.exists():
        return None

    # keep it simple: only images
    candidates = []
    for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
        candidates += list(p.glob(ext))

    if not candidates:
        return None

    latest = max(candidates, key=lambda f: f.stat().st_mtime)
    return str(latest)

def extraction_tool_enabled(ctx: RunContextWrapper[AppContext], agent: AgentBase) -> bool:
    """
    Guard function to decide whether TimetableExtractionAgent.as_tool can be called.

    We only allow timetable extraction when:
    - There is a latest_upload_path (image uploaded)
    - Both semester_start and semester_end have been set in AppContext
    """
    c = ctx.context
    return (
        c.latest_upload_path is not None
        and c.semester_start is not None
        and c.semester_end is not None
    )

@function_tool
def store_extracted_timetable(
    ctx: RunContextWrapper[AppContext],
    timetable: ExtractedTimetable,
) -> str:
    """
    Tool: Save extracted timetable events into AppContext so they persist.

    The TimetableExtractionAgent returns an ExtractedTimetable; this tool persists
    its events into ctx.context.extracted_events for later steps (conflict checks,
    calendar creation).
    """
    ctx.context.extracted_events = timetable.events
    return f"Stored {len(timetable.events)} extracted events in context."

@function_tool
def store_conflict_result(
    ctx: RunContextWrapper[AppContext],
    result: ConflictCheckResult,
) -> str:
    """
    Tool: Save conflict check results into AppContext for multi-turn resolution.

    After ConflictCheckAgent returns a ConflictCheckResult, the orchestrator calls
    this tool so conflicts can be discussed and resolved across multiple user turns.
    """
    ctx.context.pending_conflicts = result.conflicts
    return f"Stored {len(result.conflicts)} conflicts in context."

@function_tool
def set_conflict_resolution(
    ctx: RunContextWrapper[AppContext],
    conflict_id: str,
    resolution: str,
) -> str:
    """
    Tool: Set the resolution strategy for a given conflict in AppContext.

    resolution should be one of:
    - "keep_proposed"   (keep the new event, possibly delete/update existing)
    - "drop_proposed"   (skip creating the new event)
    - "cancel_existing" (delete the existing Google Calendar event)
    - "rescheduled"     (user wants the new event moved to a new slot)
    """
    conflict = next(
        (c for c in ctx.context.pending_conflicts if c.conflict_id == conflict_id),
        None,
    )
    if conflict is None:
        return f"No conflict found with id={conflict_id}"

    conflict.resolution = resolution
    return f"Marked conflict {conflict_id} as {resolution}."

@function_tool
def set_semester_dates(
    ctx: RunContextWrapper[AppContext],
    start_date: str,
    end_date: str,
) -> dict:
    """
    Tool: Store the semester start and end dates in AppContext.

    - start_date and end_date must be YYYY-MM-DD strings.
    - Ensures end_date >= start_date.
    - Returns a dict with normalized ISO date strings.
    """
    try:
        start = datetime.strptime(start_date.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(
            f"Invalid start date: {start_date!r}. Use YYYY-MM-DD (e.g. 2025-09-15)."
        )

    try:
        end = datetime.strptime(end_date.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(
            f"Invalid end date: {end_date!r}. Use YYYY-MM-DD (e.g. 2026-01-31)."
        )

    if end < start:
        raise ValueError(
            f"Semester end {end.isoformat()} is before start {start.isoformat()}."
        )

    ctx.context.semester_start = start
    ctx.context.semester_end = end

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
    }


# Top-level orchestrator agent that coordinates the whole workflow.
OrchestratorAgent = Agent(
    name="Orchestrator Agent",
    instructions=(
        """You are a calendar orchestration agent that helps users sync their timetables to their Google Calendar.
        
        Follow this workflow:
        Step 0: Before you call `timetable_extract` for the first time, you MUST know the semester start date and end date.

        Step 1: If the app_state includes latest_upload_path, call timetable_extract with that path to extract proposed events.

        When you receive the ExtractedTimetable result, call 'store_extracted_timetable'.
        Step 2: Send the output of timetable_extracts (JSON: {"events":[...events...]}) to the tool conflict_check to identify 
        any scheduling conflicts.

        When you receive the ConflictCheckResult, call `store_conflict_result`
        Step 3: If there are conflicts in the context, DO NOT create any calendar events yet. Summarize the conflicts for the user 
        in a numbered list.

        Ask the user what they want to do for each conflict (drop the new event, cancel the existing one, or reschedule).
 
        Based on their reply, call `set_conflict_resolution(conflict_id=..., resolution=...)`
        with one of: "keep_proposed", "drop_proposed", "cancel_existing", "rescheduled".

        - If the user chooses to cancel an existing meeting, call `delete_event(event_id=...)`.
        - If the user wants to move or rename an existing event, call `update_event(...)`
        with only the fields that should change (e.g. new start/end times).

        Step 4: Once all conflicts have a resolution, proceed to create calendar events.
        - When adding weekly or otherwise repeating classes from the timetable:
        - Prefer to create them as recurring events by calling `create_event` with a proper `recurrence_rule` (RRULE).
        - Use semester_start and semester_end from the context to set the UNTIL date.
        - Example RRULE: "RRULE:FREQ=WEEKLY;BYDAY=MO,WE;UNTIL=20250131T235959Z"
        """
    ),
    tools=[
        TimetableExtractionAgent.as_tool(
            tool_name="timetable_extract", 
            tool_description="Extract timetable events from an uploaded timetable screenshot.",
            is_enabled=extraction_tool_enabled,
        ),
        ConflictCheckAgent.as_tool(
            tool_name="conflict_check",
            tool_description="Check proposed events against existing calendar events to flag overlaps.",
        ),
        # Google Calendar tools
        list_events,
        delete_event,
        update_event,
        create_event,
        # Context management tools
        set_semester_dates,
        store_extracted_timetable,  
        store_conflict_result,      
        set_conflict_resolution, 
    ]
)