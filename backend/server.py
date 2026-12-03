import os
import httpx
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from livekit import api
from database import AsyncSessionLocal

from crud import get_or_create_user, create_conversation
from pathlib import Path

load_dotenv(Path(__file__).parent / ".env.local")

app = FastAPI()
async def verify_supabase_token(access_token: str):
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_PUBLISHABLE_KEY")

    if not supabase_url or not supabase_key:
        raise HTTPException(
            status_code=500,
            detail="Supabase environment variables are missing",
        )

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            f"{supabase_url}/auth/v1/user",
            headers={
                "apikey": supabase_key,
                "Authorization": f"Bearer {access_token}",
            },
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token",
        )

    return response.json()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.get("/token")
async def get_token(authorization: str | None = Header(default=None)):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authentication token is required",
        )

    scheme, _, access_token = authorization.partition(" ")

    if scheme.lower() != "bearer" or not access_token:
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization header",
        )

    authenticated_user = await verify_supabase_token(access_token)
    supabase_user_id = authenticated_user["id"]
    room_name = "voice-assistant-" + os.urandom(4).hex()
    participant_identity = "user-" + os.urandom(4).hex()

    token = (
        api.AccessToken()
        .with_identity(participant_identity)
        .with_name("User")
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,
                can_subscribe=True,
            )
        )
        .with_room_config(
            api.RoomConfiguration(
                agents=[
                    api.RoomAgentDispatch(
                        agent_name="voice-assistant",
                        deployment="dev-6b0fbbc0",
                    )
                ]
            )
        )
        .to_jwt()
    )

    async with AsyncSessionLocal() as session:
        user = await get_or_create_user(
            session,
            supabase_user_id,
        )

        conversation = await create_conversation(
            session,
            user.id,
            room_name,
        )

        await session.commit()

    return {
        "serverUrl": os.getenv("LIVEKIT_URL"),
        "participantName": participant_identity,
        "participantToken": token,
    }
