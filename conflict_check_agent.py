# conflict_check_agent.py
from agents import Agent
from google_calendar_tools import list_events

from datamodels import ConflictCheckResult

# Sub-agent that compares proposed timetable events against the user's
# existing calendar events to find overlaps.
ConflictCheckAgent = Agent(
    name="Conflict Check Agent",
    instructions=(
        """Your role is to check for scheduling conflicts between proposed timetable events and 
        existing calendar events.
        INPUT: You will receive JSON with a list of proposed events from the timetable extraction agent.
        Each event has: title, start_datetime, end_datetime, location(optional).
        Workflow:
        Step 1: For each proposed event, call list_events(...) to fetch existing calendar events
           for the relevant time range.
        Step 2: Detect overlaps between the proposed event's time range and each calendar event.
        Step 3: For each overlap, create a Conflict object with:
           - conflict_id: a short unique id (e.g. "c1", "c2", ...)
           - proposed_event: the full proposed event object
           - calendar_event_id / calendar_title / calendar_start / calendar_end / calendar_location
           - resolution: leave this null
        """
    ),
    tools=[list_events],
    output_type=ConflictCheckResult
)
