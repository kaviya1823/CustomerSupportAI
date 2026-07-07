# Multi-Agent AI Smartphone Customer Support System

This is a production-inspired, modular backend and frontend system for a **Smartphone Customer Support Portal** and **Admin Ticketing Dashboard**. The application leverages a multi-agent workflow orchestrated with **LangGraph**, retrieves answers using **LangChain + FAISS (RAG)**, stores persistent context and ticket lifecycles using **SQLite**, and integrates speech transcription (STT) and voice synthesis (TTS) for multi-channel support.

---

## Architecture Diagram

```mermaid
graph TD
    %% Customer Portals
    Customer[Customer UI Portal] -->|Chat Message / Voice File| API[FastAPI REST Backend]
    
    %% API Routing & Services
    API -->|Process Chat| Memory[Memory Service: SQLite]
    API -->|Run RAG Search| RAG[FAISS Vector Index]
    API -->|Transcribe & Synthesize| Speech[Speech Service: SpeechRecognition / gTTS]
    API -->|Orchestrate Agents| Graph[LangGraph Workflow]
    
    %% LangGraph Agents
    subgraph LangGraph AI Orchestration
        Graph --> VoiceIn[1. Voice Agent Input]
        VoiceIn --> Intent[2. Intent Detection Agent]
        
        Intent -->|Clarifications Needed| FollowUp[3. Follow-up Agent]
        Intent -->|Details Sufficient| Troubleshoot[4. Troubleshooting Agent]
        
        FollowUp -->|Limit Exceeded / Unclear| Escalate[5. Escalation Agent]
        Troubleshoot -->|Step Fails / 'Still not working'| Escalate
        
        FollowUp -->|Ask Question| VoiceOut[Voice Agent Output]
        Troubleshoot -->|Present Guide| VoiceOut
        Escalate -->|Create Ticket SUP-XXXX| VoiceOut
        
        VoiceOut --> EndGraph[END Graph Turn]
    end
    
    %% Database persistence
    Escalate -->|Snapshot Transcript & Summary| SQLite[(SQLite: support.db)]
    
    %% Admin Workflows (Out of LangGraph)
    Admin[Admin Panel Dashboard] -->|Get Tickets / Analytics| API
    Admin -->|Submit Human Reply| API
    API -->|Append Response & Update Status| SQLite
```

---

## Folder Structure

```
freshcust/
├── .env                        # Local configuration and credentials
├── requirements.txt            # Python environment packages list
├── main.py                     # FastAPI application startup
├── README.md                   # Setup guide and documentation
├── config/
│   ├── __init__.py
│   └── settings.py             # Centralized settings and logging system (logs/app.log)
├── database/
│   ├── __init__.py
│   └── connection.py           # SQLite connection pools and table migrations
├── models/
│   ├── __init__.py
│   └── schemas.py              # Pydantic JSON request/response validation schemas
├── data/
│   └── knowledge_base.json     # 32 Troubleshooting entries across 8 categories
├── services/
│   ├── __init__.py
│   ├── knowledge_base.py       # FAISS indexes, RAG similarity loaders
│   ├── speech.py               # gTTS (text-to-speech) and SpeechRecognition (speech-to-text)
│   ├── gemini_service.py       # Google Gemini integration, retries, and JSON parsing
│   └── memory.py               # SQLite session memory lifecycle controller
├── agents/
│   ├── __init__.py
│   ├── voice_agent.py          # Formats input/outputs, initiates voice playback
│   ├── intent_agent.py         # Category detection, sentiment analysis, priority override
│   ├── follow_up_agent.py      # Limits diagnostics questions to a maximum of 3
│   ├── troubleshooting_agent.py # RAG troubleshooting step generator
│   └── escalation_agent.py     # Generates AI summaries, tickets, and snapshots
├── workflows/
│   ├── __init__.py
│   ├── state.py                # TypedDict SupportState schema
│   └── support_graph.py        # LangGraph StateGraph connection maps
└── static/
    ├── customer.html           # Customer Portal UI (Polled human replies, Rating card)
    ├── admin.html              # Admin Ticket Dashboard (Analytics, Chart.js, Replies)
    ├── login.html              # Admin portal credentials page
    ├── app.js                  # Customer microphone recorder and polling scripts
    ├── admin.js                # Admin filters, assignments, and Chart.js reporting
    └── css/
        └── styles.css          # Harmonious, modern CSS styling sheets
```

---

## Technology Stack

* **Orchestration**: `LangGraph` (StateGraph workflow coordination)
* **Retrieval-Augmented Generation**: `LangChain` + `FAISS` (Local `all-MiniLM-L6-v2` offline embeddings)
* **Large Language Models**: Google Gemini API via official `google-genai` SDK (Default model: `gemini-2.5-flash`)
* **API Framework**: `FastAPI` (with Uvicorn and standard Pydantic models)
* **Persistent Database**: `SQLite` (three tables: `sessions`, `tickets`, `feedback`)
* **Speech Processing**: `SpeechRecognition` (STT transcription) and `gTTS` (TTS voice synthesis)
* **Visualizations**: `Chart.js` (rendered on Admin Panel Analytics)

---

## Installation Guide

### Prerequisites
* Python **3.9 to 3.13** installed.
* Microphone hardware if testing Customer Portal voice inputs.

### Setup Steps
1. Clone or copy the project files to your desktop:
   ```bash
   cd freshcust
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure the `.env` file in the project root:
   ```env
    GEMINI_API_KEY=your_gemini_api_key_here
    GEMINI_MODEL=gemini-2.5-flash
    CONFIDENCE_THRESHOLD=0.75
    DB_PATH=support.db
    ADMIN_USERNAME=admin
    ADMIN_PASSWORD=admin123
    LOG_LEVEL=INFO
   ```
4. Run the FastAPI application server:
   ```bash
   python main.py
   ```
5. Open your browser and navigate to:
   * **Customer Support Portal**: [http://127.0.0.1:8000/customer.html](http://127.0.0.1:8000/customer.html)
   * **Admin Access Panel**: [http://127.0.0.1:8000/admin.html](http://127.0.0.1:8000/admin.html)

---

## Database Schema

The database `support.db` is initialized on startup with the following tables:

### `sessions`
Represents the memory cache for active customer conversations.
* `session_id` (TEXT PRIMARY KEY) - UUID format.
* `conversation_history` (TEXT) - JSON-formatted array of conversation logs.
* `current_issue` (TEXT) - The issue description.
* `detected_category` (TEXT) - Classified smartphone category.
* `troubleshooting_stage` (TEXT) - Current RAG instruction context.
* `follow_up_questions_asked` (TEXT) - JSON list of diagnostic questions sent.
* `is_voice` (INTEGER) - `1` if voice mode is activated, else `0`.
* `escalation_status` (TEXT) - Lifecycle status (`Active`, `Waiting for User`, `Escalated`, `Resolved`, `Closed`).
* `ticket_id` (TEXT) - Linked ticket ID, if escalated.

### `tickets`
Stores snapshot logs of escalated cases.
* `ticket_id` (TEXT PRIMARY KEY) - Sequential `SUP-XXXX` format (starts at `SUP-1001`).
* `session_id` (TEXT) - Linked customer session ID.
* `summary` (TEXT) - AI-generated brief summary of the transcript.
* `transcript` (TEXT) - JSON snapshot of the full conversation history.
* `category` (TEXT) - Category of the smartphone issue.
* `priority` (TEXT) - Priority rating (`Low`, `Medium`, `High`).
* `sentiment` (TEXT) - Sentiment category (`Positive`, `Neutral`, `Frustrated`, `Angry`).
* `status` (TEXT) - Ticketing status (`Pending`, `In Progress`, `Resolved`, `Closed`).
* `assigned_agent` (TEXT) - Assigned human operator name.

### `feedback`
Logs customer satisfaction surveys upon ticket completion.
* `id` (INTEGER PRIMARY KEY AUTOINCREMENT)
* `ticket_id` (TEXT) - Linked ticket ID.
* `resolved` (INTEGER) - `1` if issue was resolved, else `0`.
* `rating` (INTEGER) - Star rating (1 to 5).
* `comments` (TEXT) - Additional comments.

---

## API Documentation

### System Verification
* **`GET /health`**
  Returns connectivity status of SQLite, FAISS vectors, and Google Gemini API, alongside the active model.

### Customer Portal Endpoints
* **`POST /api/chat`**
  Accepts text query input. Returns the next AI response and current session status.
* **`POST /api/chat/voice`**
  Accepts a `.wav` recording upload. Returns voice transcription, AI response, and the URL to the TTS audio speech output.
* **`GET /api/chat/history/{session_id}`**
  Retrieves the full chat list.
* **`POST /api/tickets/{ticket_id}/feedback`**
  Submits rating and survey data, marking the ticket and session as `Resolved`.

### Admin Dashboard Endpoints (Requires `Authorization: Bearer <token>` Header)
* **`POST /api/admin/login`**
  Verifies admin username and password. Returns a secure static session token.
* **`GET /api/tickets/all`**
  Returns all tickets in the queue.
* **`GET /api/tickets/pending`**
  Returns pending tickets.
* **`GET /api/tickets/{ticket_id}`**
  Returns ticket metadata and the snapshot conversation history transcript.
* **`POST /api/tickets/{ticket_id}/reply`**
  Appends the human agent reply directly into the customer session's active feed. Updates status to `In Progress`.
* **`POST /api/tickets/{ticket_id}/assign`**
  Assigns a ticket to a support operator.
* **`POST /api/tickets/{ticket_id}/status`**
  Manually overrides ticket status (`In Progress`, `Resolved`, `Closed`).
* **`GET /api/analytics`**
  Aggregates ticket stats, resolution/escalation ratios, average resolution time, sentiments, and category volume values.

---

## Guides

### Customer Portal Guide
1. Launch the Customer Portal in the browser. A greeting message will suggest smartphone support categories.
2. Type or record your issue. If you click the microphone button, grant audio permissions, speak into the mic, and click the button again to stop. The audio file will upload, transcribe, and the AI response will automatically play out loud!
3. If details are missing, the **Follow-up Agent** will ask one clarifying question at a time (e.g. phone model).
4. Once information is gathered, the **Troubleshooting Agent** queries the FAISS index and displays instructions.
5. If the troubleshooting steps fail and you respond with "still not working", the AI summarizes the case and issues a `SUP-XXXX` Ticket ID.
6. The chat window automatically checks for human support replies every 5 seconds. When a support agent responds from the admin queue, the reply displays instantly in the timeline.
7. Once marked resolved, a glassmorphic feedback popup displays, allowing you to click star ratings and log comments.

### Admin Dashboard Guide
1. Navigate to `/admin.html`. You will be redirected to the login panel. Enter username `admin` and password `admin123` (configured in `.env`).
2. **Ticket Queue**: Shows a list of escalated tickets.
   * Search box: Filter tickets by ID or session.
   * Dropdown filters: Filter tickets by Category, Status, or Priority.
   * Click a ticket to view the AI-generated issue summary, customer metadata, and the conversation transcript.
   * Click **Assign to Me** to lock the ticket.
   * Type a response in the text field and click **Send Reply**. This syncs instantly to the customer's chat.
   * Use **Mark Resolved** or **Close Ticket** once resolved.
3. **Analytics Tab**:
   * Displays AI vs. Escalation ratios, average rating, and volume.
   * Interactive charts (Doughnut, Bar, and Line charts) visualize categories, sentiments, and ticket creations per day.

---

## Troubleshooting Guide

### 1. `ModuleNotFoundError: No module named '...'`
Ensure you have activated your virtual environment and run the pip installation:
```bash
pip install -r requirements.txt
```

### 2. `sqlite3.OperationalError: database is locked`
This system avoids SQLite concurrency lock contention by committing and closing connections immediately before making calls to session memory. Ensure you do not leave manual cursor database scripts uncommitted.

### 3. Voice Autoplay Issues
Web browsers block audio autoplay unless the user has first interacted with the page. Ensure you click, type, or tap anywhere on the customer page before using voice inputs.

---

## Visual Showcase (Screenshots Placeholders)

Below are image placeholders ready to receive dashboard screenshot captures:

| Module Screen | Reference Placeholder Image |
| --- | --- |
| **Landing Page** | `![Landing Page Mockup](static/assets/images/landing_page_showcase.png)` |
| **Customer Portal** | `![Customer Support Portal](static/assets/images/customer_portal_showcase.png)` |
| **Voice Support** | `![Voice Recording Mode](static/assets/images/voice_support_showcase.png)` |
| **Admin Login** | `![Admin Authentication Form](static/assets/images/admin_login_showcase.png)` |
| **Admin Dashboard** | `![Admin Overview Stats Queue](static/assets/images/admin_dashboard_showcase.png)` |
| **Ticket Details** | `![AI Summaries and Milestones Timeline](static/assets/images/ticket_details_showcase.png)` |
| **Analytics Dashboard** | `![Chart.js Operations Diagrams](static/assets/images/analytics_dashboard_showcase.png)` |
| **Customer Feedback** | `![Resolution Stars Rating Card](static/assets/images/customer_feedback_showcase.png)` |

---

## License
Distributed under the MIT License. Suitable for final-year student portfolio submissions.
