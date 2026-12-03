# Real-Time Voice Assistant

A real-time, voice-based AI assistant built with React, TypeScript,
Python, FastAPI, LiveKit, Supabase, Whisper, Silero VAD, an LLM, and
Kokoro TTS.

This project is a learning project: each component is connected so you
can understand how audio moves from the user's microphone to an AI
response and back to the user's speakers.

> **Status:** The main end-to-end voice flow has been tested
> successfully. Authentication, conversation persistence, interruption
> handling, cancellation handling, and the LiveKit data-channel demo
> have also been tested.

## 1. What the application does

The user signs in, connects to a LiveKit room, speaks into the
microphone, and receives a spoken AI response.

Features: - Email sign-up and login with Supabase Auth. - Backend
verification of Supabase access tokens before issuing a LiveKit token. -
Real-time microphone audio through LiveKit. - Voice activity detection
(VAD). - Speech-to-text with Whisper / MLX Whisper. - AI response
generation using an LLM through OpenRouter. - Text-to-speech using
Kokoro. - Browser audio playback. - Conversation and message persistence
in Supabase PostgreSQL. - Conversation history retrieval. - Barge-in /
interruption handling. - Cancellation and cleanup of audio-processing
tasks. - A LiveKit data-channel ping/pong demonstration.

## 2. High-level architecture

``` text
SIGN-IN
React frontend + Supabase Auth
        |
        | Supabase access token
        v
FastAPI backend ---- verifies token ----> Supabase Auth
        |
        +---- creates/loads user and conversation ----> Supabase PostgreSQL
        |
        +---- returns LiveKit participant token
                         |
                         v
                 React joins LiveKit room
                         |
                         v
                 Python LiveKit agent
                         |
       microphone audio -> Silero VAD -> Whisper
                                         |
                                         v
                                  transcript text
                                         |
                                         v
                              conversation history
                                         |
                                         v
                                        LLM
                                         |
                                         v
                                  response text
                                         |
                                         v
                                    Kokoro TTS
                                         |
                                         v
                              LiveKit audio track
                                         |
                                         v
                               Browser speakers
```

The Python agent coordinates the speech-processing steps and
communicates with the browser through the LiveKit room.

## 3. Technology stack

  Technology              Purpose
  ----------------------- -------------------------------------------------
  React + TypeScript      Browser user interface
  Vite                    Frontend development server and build tooling
  Supabase Auth           User sign-up, login, and access tokens
  FastAPI                 Backend HTTP endpoint for LiveKit access tokens
  LiveKit                 Real-time audio rooms and agent communication
  LiveKit Agents          Python framework for the voice agent
  Silero VAD              Detects when the user starts and stops speaking
  Whisper / MLX Whisper   Converts speech audio into text
  LLM via OpenRouter      Generates the assistant's response
  Kokoro FastAPI          Converts response text into speech audio
  Supabase PostgreSQL     Stores users, conversations, and messages
  SQLAlchemy Async        Asynchronous database access
  Alembic                 Database schema migrations
  asyncpg                 Async PostgreSQL driver
  httpx                   Calls Supabase Auth to verify access tokens

## 4. How a voice conversation works

1.  **Sign in:** The user signs in through Supabase Auth in the React
    frontend.
2.  **Request a LiveKit token:** The frontend sends the Supabase access
    token to FastAPI's `/token` endpoint.
3.  **Verify identity:** FastAPI asks Supabase Auth to verify the access
    token and obtain the authenticated user's ID.
4.  **Create conversation:** The backend gets or creates the application
    user and creates a conversation record associated with the new
    LiveKit room.
5.  **Connect to LiveKit:** FastAPI returns the LiveKit server URL and
    participant token. The frontend joins the room.
6.  **Dispatch the agent:** LiveKit dispatches the Python agent to the
    room.
7.  **Receive microphone audio:** The agent subscribes to the user's
    microphone track.
8.  **Detect speech:** Silero VAD identifies speech segments.
9.  **Transcribe:** Whisper converts a completed speech segment into
    text.
10. **Save the user message:** The transcript is stored in PostgreSQL.
11. **Retrieve context:** The agent loads recent messages from
    conversation history.
12. **Generate a response:** The LLM receives the conversation context
    and generates a reply.
13. **Save the assistant message:** The reply is stored in PostgreSQL.
14. **Generate speech:** Kokoro converts the reply text into audio.
15. **Publish audio:** The agent publishes the generated audio to
    LiveKit, and the browser plays it.

## 5. Important concepts

### Authentication vs. authorization

Authentication answers: **Who is the user?**

Supabase Auth verifies the user's identity. The frontend sends the
resulting access token to FastAPI. The backend verifies it with Supabase
before creating a LiveKit token.

The LiveKit token grants permission to join a particular room. It is
separate from the Supabase access token.

### VAD --- Voice Activity Detection

VAD detects whether incoming audio contains speech. It helps the agent
identify speech segments instead of treating every microphone frame as a
complete user message.

### ASR --- Automatic Speech Recognition

ASR converts spoken audio into text. Whisper performs this step in this
project.

### LLM --- Large Language Model

The LLM receives the user's transcribed message and relevant
conversation history, then generates a text response.

### TTS --- Text-to-Speech

TTS converts the assistant's response text into audio. Kokoro performs
this step.

### Conversation persistence

Conversation persistence means messages are saved in PostgreSQL rather
than existing only in application memory. The agent can retrieve recent
messages when generating a response.

### Barge-in

Barge-in means the user can start speaking while the assistant is
speaking. The project uses an interruption event and audio-queue
handling to stop outdated speech from continuing.

### Cancellation and cleanup

When the LiveKit job shuts down, the agent cancels its
microphone-processing tasks and cleans up audio resources. This prevents
background tasks from continuing after the session ends.

### LiveKit data channel

A data channel sends small messages between participants in a LiveKit
room. The project includes a demonstration: the frontend sends `ping`,
and the agent responds with `pong`.

## 6. Project structure

The known project directories and files include:

``` text
Voice agaent/
├── backend/
│   ├── agent.py
│   ├── server.py
│   ├── database.py
│   ├── models.py
│   ├── crud.py
│   ├── alembic/
│   ├── .env.local
│   └── ...
│
└── frontend/
    ├── src/
    │   ├── App.tsx
    │   └── lib/
    │       └── supabase.ts
    ├── .env.local
    ├── package.json
    └── ...
```

The separate Kokoro FastAPI installation is outside the project
directory in the local development setup. This is a representative
structure based on the files used during implementation; keep filenames
in sync with your local repository.

## 7. Environment variables

Create the appropriate local environment files. **Never commit real
credentials, passwords, or tokens to Git.**

### Backend: `backend/.env.local`

The backend configuration uses these variables:

``` env
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_PUBLISHABLE_KEY=YOUR_SUPABASE_PUBLISHABLE_KEY

DATABASE_URL=YOUR_POSTGRESQL_CONNECTION_URL

LIVEKIT_URL=YOUR_LIVEKIT_SERVER_URL
LIVEKIT_API_KEY=YOUR_LIVEKIT_API_KEY
LIVEKIT_API_SECRET=YOUR_LIVEKIT_API_SECRET

# Add any other variables required by your current agent.py,
# such as your LLM provider key and local service settings.
```

### Frontend: `frontend/.env.local`

Vite exposes variables prefixed with `VITE_` to browser code. Only put
browser-safe values here. Do not put database passwords, service-role
keys, or private API secrets in frontend variables.

``` env
VITE_SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=YOUR_SUPABASE_PUBLISHABLE_KEY
```

The publishable key is intended for frontend use. Database credentials
and private provider keys belong only in backend configuration.

## 8. Running the project locally

Run each service in its own terminal.

### Terminal 1 --- FastAPI token server

``` bash
cd "/Users/atharva/PracAI/Voice agaent/backend"
uv run uvicorn server:app --reload --host 127.0.0.1 --port 8000
```

This server verifies Supabase access tokens, creates the application
user/conversation records, and returns LiveKit connection details.

### Terminal 2 --- LiveKit agent

``` bash
cd "/Users/atharva/PracAI/Voice agaent/backend"
lk agent dev
```

This starts the Python agent worker and connects it to the LiveKit Cloud
project.

### Terminal 3 --- Kokoro TTS server

``` bash
cd "/Users/atharva/PracAI/Kokoro-FastAPI"
./start-gpu_mac.sh
```

This starts the local Kokoro speech-generation service used by the
agent.

### Terminal 4 --- React frontend

``` bash
cd "/Users/atharva/PracAI/Voice agaent/frontend"
npm run dev
```

Open the local Vite address printed by the terminal. In the current
setup, this is:

``` text
http://localhost:5173/
```

Keep all four services running while testing a voice conversation.

## 9. Database

The application uses Supabase PostgreSQL with SQLAlchemy's asynchronous
API.

The database models include: - **User:** application user associated
with a Supabase-authenticated identity. - **Conversation:** a
conversation associated with a user and a LiveKit room. - **Message:** a
user or assistant message belonging to a conversation.

Alembic manages schema migrations. Apply migrations using the project's
configured Alembic environment:

``` bash
uv run alembic upgrade head
```

A basic database connectivity check can be run from the backend
directory:

``` bash
uv run python - <<'PY'
import asyncio
from sqlalchemy import text
from database import engine

async def test_connection():
    try:
        async with engine.connect() as connection:
            result = await connection.execute(text("SELECT 1"))
            print("Database connection successful!")
            print("Query result:", result.scalar())
    finally:
        await engine.dispose()

asyncio.run(test_connection())
PY
```

Expected output:

``` text
Database connection successful!
Query result: 1
```

## 10. Testing checklist

The following checks were reported as successful during final
integration testing:

-   [x] Supabase email sign-up and login.
-   [x] Backend rejects a request to `/token` without an authentication
    token.
-   [x] Backend verifies an authenticated Supabase access token.
-   [x] PostgreSQL connection and query.
-   [x] Frontend obtains a LiveKit token and connects to a room.
-   [x] LiveKit agent registers and joins the room.
-   [x] Agent subscribes to microphone audio.
-   [x] Speech is transcribed by Whisper.
-   [x] LLM generates a response.
-   [x] User and assistant messages are persisted.
-   [x] Conversation history is retrieved and used in a later response.
-   [x] Kokoro generates speech and the browser plays the response.
-   [x] Barge-in / interruption behavior.
-   [x] Cancellation and audio-task cleanup on shutdown.
-   [x] Frontend-to-agent data-channel ping/pong.

## 11. Troubleshooting notes

### Frontend remains on "Getting access token..."

Check the FastAPI terminal. The browser may be waiting for the `/token`
request to finish. Inspect the HTTP status and backend traceback.

### `/token` returns `401 Unauthorized`

Check that the frontend is logged in and sends the Supabase access token
in this header:

``` text
Authorization: Bearer <access_token>
```

Also check that the backend Supabase URL and publishable key are
correct.

### Database connection times out

Check `DATABASE_URL`, Supabase project availability, network connection,
pooler hostname, port, username, and password. Do not share the database
password in logs or support messages.

### Agent joins but does not process speech

Check the agent logs for microphone subscription, VAD events,
transcription output, and errors from speech or LLM services.

### Agent publishes audio but nothing is heard

Check that the browser is connected to the correct room, audio playback
is enabled, and the browser has permission to play audio. Also verify
the Kokoro service and agent logs.

## 12. Security notes

-   Keep `backend/.env.local` and `frontend/.env.local` out of version
    control.
-   Never commit database passwords, LiveKit API secrets, or private LLM
    provider keys.
-   Never expose a Supabase service-role key in frontend code.
-   Use the Supabase publishable key in the browser and verify user
    access tokens on the backend.
-   Rotate any credential that is accidentally exposed.
-   Use HTTPS and appropriate production CORS settings before deploying
    publicly.

## 13. Scope and learning outcomes

This README documents the current learning project and its tested
functionality. It does not imply that the application is
production-hardened.

This project brings together important software engineering concepts:

-   Frontend/backend communication.
-   HTTP APIs and bearer-token authentication.
-   Asynchronous Python and `asyncio`.
-   Real-time communication and audio tracks.
-   Event-driven programming.
-   Speech recognition and speech synthesis.
-   Database models, migrations, and CRUD operations.
-   Conversation history and persistence.
-   Task cancellation, interruption, and resource cleanup.
-   Client/server data-channel messaging.

The key architectural idea is that the browser, FastAPI server, LiveKit
agent, database, LLM, and TTS service each have a separate
responsibility. The system works because those components communicate
through clearly defined interfaces.
