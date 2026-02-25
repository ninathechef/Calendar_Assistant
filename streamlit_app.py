import streamlit as st
from pathlib import Path
import datetime, zoneinfo

from orchestration_agent import OrchestratorAgent, pick_latest_upload
from datamodels import AppContext
from agents import Runner, SQLiteSession

# ---- Streamlit page config ----
st.set_page_config(page_title="Calendar Agent", page_icon="🗓️")

# ---- Initialize persistent state for this browser session ----
# We use st.session_state to keep a long-lived agent session and app context
# across Streamlit reruns.

# Create agent session store once
if "session" not in st.session_state: 
    # SQLiteSession persists the LLM agent's internal state between calls
    st.session_state.session = SQLiteSession("streamlit_session")

# Create shared app context once
if "ctx" not in st.session_state:
    # Shared context object for the whole app (uploads dir, semester dates, etc.) 
    st.session_state.ctx = AppContext(
        uploads_dir="uploads"
    )

# Chat history across reruns
if "messages" not in st.session_state: 
    # Chat history for the Streamlit UI (user + assistant messages)
    st.session_state.messages = []

# Convenience alias to the app context
ctx: AppContext = st.session_state.ctx 

st.title("Calendar Assistant")

# ---- File upload UI ----
uploaded = st.file_uploader(
    "Upload timetable image", type=["png", "jpg", "jpeg", "webp"]
)
if uploaded:
    # Ensure the uploads folder exists
    uploads_dir = Path(ctx.uploads_dir)             
    uploads_dir.mkdir(parents=True, exist_ok=True)

    # Save the upload file to disk  
    saved_path = uploads_dir / uploaded.name        
    saved_path.write_bytes(uploaded.getbuffer())

    # Tell the app which file to use in the context
    ctx.latest_upload_path = str(saved_path)        
    st.success(f"Saved {saved_path.name}")          

# ---- Render past chat messages ----
for msg in st.session_state.messages:
    # msg["role"] is either "user" or "assistant"
    with st.chat_message(msg["role"]):  
        st.markdown(msg["content"])    

# ---- Chat input + agent call ----
if prompt := st.chat_input(
    "Upload a timetable image and ask me to sync it to your calendar!"
):
    
    # 1) Store and echo the user's message in the UI
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 2) Refresh context with the latest uploaded file
    #    (auto-picks newest file in the uploads dir if there are multiple)
    ctx.latest_upload_path = pick_latest_upload(ctx.uploads_dir)

    # 3) Build an [APP_STATE ...] hint so the LLM orchestrator can "see"
    #    the current file path and today's date/time.
    tz = zoneinfo.ZoneInfo("Europe/Brussels") 
    today_iso = datetime.datetime.now(tz).isoformat()
    app_state = f"[APP_STATE latest_upload_path={ctx.latest_upload_path} today={today_iso}]"
    composed_input = f"{prompt}\n\n{app_state}"

    # 4) Call the OrchestratorAgent and render the reply
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try: 
                # Run the orchestrator agent with the shared session + context
                result = Runner.run_sync(
                    OrchestratorAgent,
                    composed_input,
                    session=st.session_state.session,
                    context=ctx,
                )

                reply = result.final_output

                # Store and show the assistant message
                st.session_state.messages.append(
                    {"role": "assistant", "content": reply}
                )
                st.markdown(reply)
            
            except Exception as e:
                # If anything failed inside the agents, show a visible error
                st.error(f"Error during agent execution: {e}")


    