# Scheduling_AI_Agent

# Calendar Agent Test

An AI-powered assistant that:

- Reads a screenshot of your **university timetable**.
- Extracts structured **events** (courses, times, locations).
- Checks for **conflicts** with your existing **Google Calendar**.
- Interacts with you to **resolve conflicts** (cancel meetings, drop classes, reschedule).
- Creates (possibly **recurring**) events in Google Calendar with the correct **time zone**.
- Is able to list, create, update and delete events.

---

## Project Structure

calendar_agent_test/
├─ .env
├─ secrets/
│  ├─ credentials.json     # Google OAuth client credentials
│  └─ token.json           # Generated OAuth token (first run)
├─ uploads/                # Saved timetable screenshots
├─ conflict_check_agent.py
├─ datamodels.py
├─ google_calendar_tools.py
├─ orchestration_agent.py
├─ streamlit_app.py
└─ timetable_extraction_agent.py

---

## High-Level Architecture

The system has 5 main “actors”:

* **User** – uploads timetable images and chats.
* **Streamlit app** – UI + glue; passes messages and context into the agents.
* **OrchestratorAgent** – coordinates everything; the “brain”.
* **TimetableExtractionAgent** – reads timetable screenshot → events.
* **ConflictCheckAgent** – compares proposed events to Google Calendar → conflicts.
* **Google Calendar Tools** – thin wrappers around the Google Calendar API.

---
## Setup Instructions

### 1. Prerequisites

* Python 3.11+ recommended. (no Python 3.14, does not work with streamlit)
* Google account and project with **Calendar API enabled**.
* OAuth 2.0 credentials JSON file.

### 2. Install Dependencies

```bash
python -m venv .venv
source .venv\Scripts\activate   # for Windows

pip install streamlit google-api-python-client \
            google-auth-httplib2 google-auth-oauthlib \
            python-dotenv pydantic

pip install -m requirement.txt
# plus whatever library provides `agents`
```

### 3. Configure Google Calendar Access

1. Add your OAuth client secret into secrets/credentials.json file:

   ```text
   secrets/credentials.json
   ```

2. Open an `.env` file in the project root and add your google calendar id:

   ```env
   GCAL_CALENDAR_ID=your_calendar_id_here@group.calendar.google.com
   ```

3. First time you run and trigger a Calendar action:

   * A browser window opens for Google OAuth.
   * A token file is created:

     * `secrets/token.json`

### 4. Run the App

```bash
streamlit run streamlit_app.py
```

Open the URL (usually `http://localhost:8501`).

---

## Usage Guide

1. Open the app in your browser.

2. Upload a timetable image (`.png`, `.jpg`, `.jpeg`, `.webp`).

3. Type a request, e.g.:

   > `Please sync this timetable to my Google Calendar.`

4. When asked, provide semester dates:

   > `2025-09-16 to 2026-01-31`

5. Wait while the assistant:

   * Extracts classes from the timetable.
   * Checks your Google Calendar for overlaps.

6. When conflicts are shown, answer how to handle them:

   * “Cancel the standup, keep Linear Algebra.”
   * “Drop the Thursday class.”
   * “Move the meeting to the afternoon.”

7. After you confirm, the assistant:

   * Deletes or updates conflicting events (if requested).
   * Creates one-off or recurring events for your classes.
   * Summarizes what it did.

8. Verify your calendar in Google Calendar’s web or mobile UI.

---

## Flow Diagram

**User**
  |
  | 1. Upload image + "Sync this timetable"
  v
**Streamlit UI**
  - saves image to uploads/
  - updates ctx.latest_upload_path
  - builds [APP_STATE ...]
  - calls OrchestratorAgent(...)
  |
  v
**OrchestratorAgent**
  | 2. Need semester dates?
  |    - If missing, ask user and call set_semester_dates
  |
  | 3. Call timetable_extract(path=...)
  v
**TimetableExtractionAgent**
  - load_timetable_image(path)
  - get_semester_dates() from AppContext
  - parse image -> ExtractedTimetable(events)
  |
  v
**OrchestratorAgent**
  - store_extracted_timetable(events) in AppContext
  | 4. Call conflict_check(events)
  v
**ConflictCheckAgent**
  - for each event:
      list_events(...) from Google Calendar
      compare times -> build Conflict objects
  - return ConflictCheckResult(conflicts)
  |
  v
**OrchestratorAgent**
  - store_conflict_result(conflicts) in AppContext
  - summarize conflicts to user
  - ask: keep class? cancel meeting? drop class? reschedule?
  |
  v
**User**
  - replies with decisions
  |
  v
**OrchestratorAgent**
  - set_conflict_resolution(conflict_id, resolution)
  - for cancel_existing -> delete_event(event_id)
  - for move existing -> update_event(...)
  - for keep/rescheduled -> create_event(..., recurrence_rule)
  - send final summary reply
  |
  v
**Streamlit UI**
  - renders assistant reply

---

## Concrete Example: “Linear Algebra vs Team Standup”

To make the flow more accessible, here’s a concrete scenario.

### Timetable Screenshot

The uploaded timetable screenshot contains:

* **Linear Algebra**

  * Monday 10:00–12:00
  * Every week during the semester
  * Location: Room 101

Your existing Google Calendar already has:

* **Team Standup**

  * Monday 10:30–11:00
  * Weekly recurring event

### Step-by-Step Walkthrough

#### 1. User uploads and asks

You open the Streamlit app and:

1. Upload `timetable.png`.
2. Type:

   > `Sync this timetable to my Google Calendar.`

`streamlit_app.py`:

* Saves the file as `uploads/timetable.png`.
* Sets `ctx.latest_upload_path = "uploads/timetable.png"`.
* Adds an app-state hint:
  `[APP_STATE latest_upload_path=uploads/timetable.png today=2025-09-01T10:00:00+02:00]`
* Calls `OrchestratorAgent` via:

```python
Runner.run_sync(
    OrchestratorAgent,
    composed_input,           # user text + APP_STATE
    session=SQLiteSession("streamlit_session"),
    context=ctx,              # shared AppContext
)
```

#### 2. Orchestrator asks for semester dates

Inside `OrchestratorAgent`:

* It sees that it **must know** `semester_start` and `semester_end` before calling `timetable_extract`.
* `AppContext` has `semester_start = None`, `semester_end = None`.

So it asks:

> “Before I can process your timetable, what are the start and end dates of your semester?
> Please answer in the format YYYY-MM-DD to YYYY-MM-DD (for example: 2025-09-16 to 2026-01-31).”

You answer:

> `2025-09-16 to 2026-01-31`

The orchestrator calls the tool:

```python
set_semester_dates(start_date="2025-09-16", end_date="2026-01-31")
```

That updates the context:

```python
ctx.semester_start = date(2025, 9, 16)
ctx.semester_end   = date(2026, 1, 31)
```

Now semester bounds are set for all downstream agents.

#### 3. Timetable extraction

Orchestrator calls:

```python
timetable_extract(path=ctx.latest_upload_path)
# e.g. timetable_extract(path="uploads/timetable.png")
```

`TimetableExtractionAgent`:

1. Calls `load_timetable_image(path)`:

   * Reads the image as bytes.
   * Encodes it as a data URL (`ToolOutputImage`) for the vision model.

2. Calls `get_semester_dates(ctx)`:

   * Receives `{ "start": "2025-09-16", "end": "2026-01-31" }`.

3. Reads the timetable grid and translates it into absolute datetimes within the semester range.

It returns an `ExtractedTimetable`, for example:

```json
{
  "events": [
    {
      "title": "Linear Algebra",
      "start_datetime": "2025-09-22T10:00:00",
      "end_datetime": "2025-09-22T12:00:00",
      "location": "Room 101"
    }
  ]
}
```

The orchestrator persists this in `AppContext` by calling:

```python
store_extracted_timetable(timetable)
# ctx.extracted_events = timetable.events
```

#### 4. Conflict detection

Next, the orchestrator calls:

```python
conflict_check(events=ctx.extracted_events)
```

`ConflictCheckAgent`:

* For each proposed event:

  * Uses `list_events(time_min, time_max)` to query Google Calendar around that time.

  * Gets back, for example:

    ```json
    {
      "id": "standup123",
      "summary": "Team Standup",
      "start": "2025-09-22T10:30:00+02:00",
      "end": "2025-09-22T11:00:00+02:00"
    }
    ```

  * Detects that 10:00–12:00 overlaps with 10:30–11:00.

* Builds a `Conflict` object:

  ```json
  {
    "conflict_id": "c1",
    "proposed_event": {
      "title": "Linear Algebra",
      "start_datetime": "2025-09-22T10:00:00",
      "end_datetime": "2025-09-22T12:00:00",
      "location": "Room 101"
    },
    "calendar_event_id": "standup123",
    "calendar_title": "Team Standup",
    "calendar_start": "2025-09-22T10:30:00+02:00",
    "calendar_end": "2025-09-22T11:00:00+02:00",
    "calendar_location": null,
    "resolution": null
  }
  ```

* Returns `ConflictCheckResult(conflicts=[...])`.

The orchestrator calls:

```python
store_conflict_result(result)
# ctx.pending_conflicts = result.conflicts
```

Now `AppContext.pending_conflicts` contains conflict `c1`.

#### 5. Conversation about conflicts

The orchestrator inspects `ctx.pending_conflicts` and replies:

> “I found 1 conflict:
>
> 1. **Linear Algebra** on Monday 10:00–12:00 conflicts with your existing **Team Standup** from 10:30–11:00.
>
> What would you like to do?
>
> * A) Keep the class and cancel the standup
> * B) Keep the standup and skip this class
> * C) Try to move one of them to another slot”

You answer:

> “Keep the class, cancel the standup.”

The orchestrator:

1. Records the decision:

   ```python
   set_conflict_resolution(conflict_id="c1", resolution="cancel_existing")
   ```

2. Uses `calendar_event_id="standup123"` from the conflict and calls:

   ```python
   delete_event(event_id="standup123")
   ```

   → The standup is removed from Google Calendar.

3. Creates the recurring **Linear Algebra** class:

   ```python
   create_event(
       summary="Linear Algebra",
       start_iso="2025-09-22T10:00:00+02:00",
       end_iso="2025-09-22T12:00:00+02:00",
       location="Room 101",
       recurrence_rule="RRULE:FREQ=WEEKLY;BYDAY=MO;UNTIL=20260131T235959Z"
   )
   ```

   Internally, `create_event`:

   * Adds `"timeZone": "Europe/Brussels"` to both `start` and `end`.
   * Sends the request to the Google Calendar API.

The orchestrator then sends a final summary back to you:

> “I cancelled your weekly ‘Team Standup’ that overlapped with Linear Algebra, and I created a weekly Linear Algebra class on Mondays 10:00–12:00 for the rest of the semester.”

Streamlit renders this message and stores it in the chat history.

---

## Components in More Detail

### Streamlit UI (`streamlit_app.py`)

* Handles:

  * File uploads.
  * Chat input.
  * Rendering conversation history.
* Maintains:

  * `SQLiteSession` for the agent.
  * `AppContext` for shared state.
  * `messages` for Streamlit’s chat display.
* For each user message:

  * Attaches an `[APP_STATE ...]` hint.
  * Calls `OrchestratorAgent` with `Runner.run_sync(...)`.

### Orchestrator Agent (`orchestration_agent.py`)

* Central coordinator.
* Uses tools:

  * `timetable_extract` (TimetableExtractionAgent).
  * `conflict_check` (ConflictCheckAgent).
  * `list_events`, `create_event`, `delete_event`, `update_event` (Google).
  * `set_semester_dates`, `store_extracted_timetable`, `store_conflict_result`, `set_conflict_resolution` (context helpers).
* Operates like a **state machine**:

  1. Ensure semester dates.
  2. Extract events from timetable.
  3. Check conflicts.
  4. Discuss and resolve conflicts with user.
  5. Write changes to Google Calendar.

### Timetable Extraction Agent (`timetable_extraction_agent.py`)

* Specializes in reading the timetable screenshot.
* Tools:

  * `load_timetable_image(path)` → vision input.
  * `get_semester_dates(ctx)` → bounds of semester.
* Output:

  * `ExtractedTimetable` with a list of `Event` objects.

### Conflict Check Agent (`conflict_check_agent.py`)

* Specializes in checking overlaps.
* Tools:

  * `list_events(time_min_iso, time_max_iso)` to query Google Calendar.
* Output:

  * `ConflictCheckResult` with a list of `Conflict` objects.

### Google Calendar Tools (`google_calendar_tools.py`)

* `list_events(time_min_iso, time_max_iso)`

  * Lists Google Calendar events in a window.
* `create_event(...)`

  * Creates one-off or recurring events.
  * Always sets `"timeZone": "Europe/Brussels"` for start/end.
* `delete_event(event_id)`

  * Deletes an existing event.
* `update_event(...)`

  * Updates summary, times, location, recurrence, etc.

### Data Models (`datamodels.py`)

* `Event`

  * A single candidate timetable event.
* `ExtractedTimetable`

  * List of proposed events.
* `Conflict`

  * Link between an `Event` and a conflicting calendar event, plus a `resolution` field.
* `ConflictCheckResult`

  * Aggregates conflicts from the conflict agent.
* `AppContext`

  * Shared state for the whole app: uploads, semester bounds, extracted events, pending conflicts.

---


## Extending the Project

Some ideas:

* **Multiple time zones**
  Add `time_zone` to `AppContext` + `set_time_zone` tool; pass it into `create_event` and `update_event`.

* **Different calendars per user**
  Add a field in `AppContext` for `calendar_id` and let the user pick which calendar to sync.

* **ICS export**
  Build a tool that converts `Event` objects to `.ics` format for manual import.

* **Smarter conflict policies**
  Encode preferences (e.g. “never cancel personal events”, “prefer classes over meetings”) and let the orchestrator follow them automatically.

---