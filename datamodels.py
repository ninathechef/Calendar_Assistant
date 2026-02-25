from typing import Optional
from pydantic import BaseModel, Field
from datetime import date, datetime
from typing import List

class Event(BaseModel):
    """
    A proposed timetable event that we may add to Google Calendar.
    """
    id: Optional[str] = None    
    title: str
    start_datetime: datetime  # ISO format
    end_datetime: datetime    # ISO format
    location: Optional[str] = None

class ExtractedTimetable(BaseModel):
    """
    Output type of the TimetableExtractionAgent.
    """
    events: List[Event] = Field(default_factory=list)

class Conflict(BaseModel):
    """
    A conflict between a proposed event and an existing calendar event.

    - conflict_id: a short ID (e.g. "c1") used to refer to this conflict in conversation.
    - proposed_event: the timetable event we want to create.
    - calendar_* fields: the existing Google Calendar event that conflicts with it.
    - resolution: how the user decided to resolve the conflict, if at all.
    """
    conflict_id: str

    # Proposed event from the timetable
    proposed_event: Event

    # Existing Google Calendar event
    calendar_event_id: str
    calendar_title: str
    calendar_start: datetime
    calendar_end: datetime
    calendar_location: Optional[str] = None

    # How the user decided to resolve this conflict (if at all)
    resolution: Optional[str] = None  # "keep_proposed", "drop_proposed", "cancel_existing", "rescheduled"

class ConflictCheckResult(BaseModel):
    """
    Structured output of the conflict check agent.
    """
    conflicts: List[Conflict] = Field(default_factory=list)

class AppContext(BaseModel):
    """
    Shared application context passed to all agents.

    - uploads_dir: where timetable images are stored.
    - latest_upload_path: path of the most recently uploaded timetable image.
    - semester_start / semester_end: semester date boundaries.
    - extracted_events: events extracted from the timetable.
    - pending_conflicts: conflicts discovered when comparing to Google Calendar.
    """
    uploads_dir: str = "uploads"
    latest_upload_path: Optional[str] = None
    semester_start: date = None
    semester_end: date = None
    extracted_events: List[Event] = Field(default_factory=list)
    pending_conflicts: List[Conflict] = Field(default_factory=list)