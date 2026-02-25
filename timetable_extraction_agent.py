import base64
from pathlib import Path

from agents import Agent, ToolOutputImage, function_tool, RunContextWrapper
from datamodels import AppContext

from datamodels import AppContext, ExtractedTimetable 

@function_tool
def load_timetable_image(path: str) -> ToolOutputImage:
    """
    Tool: Load a local image file and return it as ToolOutputImage so the model can "see" it.

    The OrchestratorAgent passes the timetable screenshot path to this tool.
    The tool reads bytes, encodes them as a data URL, and returns it for vision models.
    """
    data = Path(path).read_bytes()
    b64 = base64.b64encode(data).decode("utf-8")

    suffix = Path(path).suffix.lower()
    mime = "image/png" if suffix == ".png" else "image/jpeg"
    data_url = f"data:{mime};base64,{b64}"

    return ToolOutputImage(image_url=data_url, detail="high")

@function_tool
def get_semester_dates(ctx: RunContextWrapper[AppContext]) -> dict:
    """
    Tool: Return the semester start and end dates as ISO strings.

    The OrchestratorAgent must have called set_semester_dates earlier. If the dates
    are still missing, this will raise an error to signal a workflow bug.
    """
    if ctx.context.semester_start is None or ctx.context.semester_end is None:
        raise ValueError("Semester dates are not set in AppContext.")

    return {
        "start": ctx.context.semester_start.isoformat(),
        "end": ctx.context.semester_end.isoformat(),
    }

# Sub-agent responsible solely for reading the timetable screenshot
# and producing structured events.
TimetableExtractionAgent = Agent(
    name="Timetable Extraction Agent",
    instructions=(
        """
        You extract timetable events from a screenshot.
        Workflow:
        1) Call load_timetable_image(path) using the path you are given.
        2) Call get_semester_dates() to obtain:
           - start: semester start date (YYYY-MM-DD)
           - end: semester end date (YYYY-MM-DD)

           Use these bounds when translating timetable entries (e.g. week numbers or ranges)
           into concrete datetimes within the semester.
        3) Extract all events from the timetable.
        """
    ),
    tools=[load_timetable_image, get_semester_dates],
    output_type=ExtractedTimetable,
)