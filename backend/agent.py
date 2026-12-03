
import asyncio
import os
from pathlib import Path
import httpx
import numpy as np
import mlx_whisper

from dotenv import load_dotenv
from openai import AsyncOpenAI

from scipy.signal import resample_poly

from livekit import rtc
from database import AsyncSessionLocal

from crud import (
    get_conversation_by_room_id,
    save_message,
    get_conversation_history,
)
from livekit.agents.utils.audio import AudioByteStream
from livekit.plugins import silero
from livekit.agents import AgentServer, AutoSubscribe, JobContext, cli
from livekit.agents import vad as agents_vad


# --------------------------------------------------
# 1. Load environment variables
# --------------------------------------------------

load_dotenv(Path(__file__).parent / ".env.local")


# --------------------------------------------------
# 2. OpenRouter LLM client
# --------------------------------------------------

llm_client = AsyncOpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY"),
    base_url="https://openrouter.ai/api/v1",
)

# --------------------------------------------------
# Kokoro TTS client
# --------------------------------------------------

KOKORO_URL = "http://127.0.0.1:8880"

tts_client = httpx.AsyncClient(timeout=120.0)
# --------------------------------------------------
# 3. LiveKit server and Silero VAD
# --------------------------------------------------

server = AgentServer()

vad = silero.VAD.load(
    min_silence_duration=0.8,
)


# --------------------------------------------------
# 4. Send text to OpenRouter and get a response
# --------------------------------------------------

async def get_llm_response(conversation_id) -> str:
    try:
        # Retrieve the latest 20 messages from Supabase
        async with AsyncSessionLocal() as session:
            history = await get_conversation_history(
                session,
                conversation_id,
                limit=20,
            )

        # Prepare messages for the LLM
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a helpful, friendly voice assistant. "
                    "Give clear and concise answers."
                ),
            }
        ]

        # Add previous conversation messages
        for message in history:
            messages.append({
                "role": message.role,
                "content": message.content,
            })

        # Send conversation history to OpenRouter
        response = await llm_client.chat.completions.create(
            model=os.getenv("OPENROUTER_MODEL"),
            messages=messages,
        )

        return response.choices[0].message.content or ""

    except Exception as e:
        print(f"LLM ERROR: {e}", flush=True)
        return "Sorry, I couldn't generate a response right now."

# --------------------------------------------------
# Generate speech using Kokoro
# --------------------------------------------------

async def generate_speech(text: str) -> bytes:

    response = await tts_client.post(
        f"{KOKORO_URL}/v1/audio/speech",
        json={
            "model": "kokoro",
            "voice": "af_heart",
            "input": text,
            "response_format": "pcm",
            "stream": False,
        },
    )

    response.raise_for_status()

    return response.content
# --------------------------------------------------
# 5. Receive and process microphone audio
# --------------------------------------------------
# --------------------------------------------------
# Publish generated audio through LiveKit
# --------------------------------------------------

async def publish_audio(
    audio_bytes: bytes,
    audio_source: rtc.AudioSource,
    interrupt_event: asyncio.Event,
):

    audio_stream = AudioByteStream(
        sample_rate=24000,
        num_channels=1,
        samples_per_channel=2400,
    )

    frames = audio_stream.push(audio_bytes)
    frames.extend(audio_stream.flush())

    for frame in frames:

        # Stop publishing if the user starts speaking
        if interrupt_event.is_set():
            print("Playback interrupted by user!", flush=True)
            return

        await audio_source.capture_frame(frame)

    print("Assistant audio published!", flush=True)



async def read_audio(
    track: rtc.RemoteAudioTrack,
    audio_source: rtc.AudioSource,
    conversation_id,
):
    audio_stream = rtc.AudioStream(track)
    vad_stream = vad.stream()

    # Queue for completed speech segments
    audio_queue = asyncio.Queue()

    interrupt_event = asyncio.Event()

    # Process completed speech segments
    async def process_audio_queue():

        while True:
            chunk = await audio_queue.get()

            if chunk is None:
                break

            # Reset interruption signal for the new user turn
            interrupt_event.clear()

            try:
                # Resample 48 kHz to 16 kHz
                audio_16k = resample_poly(
                    chunk.astype(np.float32),
                    up=1,
                    down=3,
                )

                # Normalize audio
                audio_16k = audio_16k / 32768.0

                rms = np.sqrt(np.mean(audio_16k ** 2))

                print(
                    f"Audio RMS level: {rms:.4f}",
                    flush=True,
                )

                if rms < 0.01:
                    print("Skipping quiet speech segment", flush=True)
                    continue

                # Speech-to-text using Whisper
                print("Transcribing complete speech segment...", flush=True)

                result = await asyncio.to_thread(
                    mlx_whisper.transcribe,
                    audio_16k,
                    path_or_hf_repo="mlx-community/whisper-tiny-mlx",
                    language="en",
                )

                transcribed_text = result["text"].strip()

                if not transcribed_text:
                    continue
                
                # Save the user's message to the database
                async with AsyncSessionLocal() as session:

                    await save_message(
                        session,
                        conversation_id,
                        "user",
                        transcribed_text,
                    )

                    await session.commit()

                print("User message saved to database!", flush=True)

                print(
                    "TRANSCRIPTION:",
                    transcribed_text,
                    flush=True,
                )

                # Generate LLM response
                print("Thinking...", flush=True)

                answer = await get_llm_response(conversation_id)

                # Save the assistant's response to the database
                async with AsyncSessionLocal() as session:

                    await save_message(
                        session,
                        conversation_id,
                        "assistant",
                        answer,
                    )

                    await session.commit()

                print("Assistant message saved to database!", flush=True)

                print("ASSISTANT:", answer, flush=True)

                # Generate speech using Kokoro
                print("Generating speech...", flush=True)

                audio_bytes = await generate_speech(answer)

                # Check whether the user interrupted during speech generation
                if interrupt_event.is_set():
                    print("Skipping outdated assistant response!", flush=True)
                    continue

                # Publish assistant audio
                await publish_audio(
                    audio_bytes,
                    audio_source,
                    interrupt_event,
                )

            except Exception as e:
                print(f"AUDIO PROCESSING ERROR: {e}", flush=True)

    # Monitor Silero VAD events
    async def monitor_vad():

        async for event in vad_stream:

            if event.type == agents_vad.VADEventType.START_OF_SPEECH:

                print("VAD: Speech started!", flush=True)
                # Signal that the user wants to interrupt
                interrupt_event.set()

                audio_source.clear_queue()

            elif event.type == agents_vad.VADEventType.END_OF_SPEECH:

                print(
                    f"VAD: Speech ended! Duration: "
                    f"{event.speech_duration:.2f}s",
                    flush=True,
                )

                # Get all audio frames belonging to this speech segment
                if event.frames:

                    speech_frames = [
                        np.frombuffer(frame.data, dtype=np.int16)
                        for frame in event.frames
                    ]

                    complete_speech = np.concatenate(speech_frames)

                    # Send the complete segment for processing
                    await audio_queue.put(complete_speech)

                    print(
                        "Complete speech segment added to queue!",
                        flush=True,
                    )

    vad_task = asyncio.create_task(monitor_vad())
    processing_task = asyncio.create_task(process_audio_queue())

    cancelled = False

    try:

        # Continuously capture microphone audio
        async for event in audio_stream:

            frame = event.frame

            # Send every incoming frame to Silero
            vad_stream.push_frame(frame)

    except asyncio.CancelledError:
        cancelled = True
        print("Audio processing task cancelled!", flush=True)
        raise

    finally:

        if cancelled:

            print("Cleaning up cancelled audio tasks...", flush=True)

            # Cancel both child tasks
            vad_task.cancel()
            processing_task.cancel()

            # Wait for both tasks to finish cancellation
            await asyncio.gather(
                vad_task,
                processing_task,
                return_exceptions=True,
            )

        else:

            # Finish processing remaining VAD events
            vad_stream.end_input()

            await vad_task

            # Tell the processing task that no more segments are coming
            await audio_queue.put(None)

            await processing_task

        # Close audio streams
        await vad_stream.aclose()
        await audio_stream.aclose()

        print("Audio resources cleaned up!", flush=True)

# --------------------------------------------------
# 6. LiveKit agent entrypoint
# --------------------------------------------------

@server.rtc_session(agent_name="voice-assistant")
async def entrypoint(ctx: JobContext):

    print(
        f"Agent assigned to room: {ctx.room.name}",
        flush=True,
    )
        # Find the database conversation for this LiveKit room
    async with AsyncSessionLocal() as session:

        conversation = await get_conversation_by_room_id(
            session,
            ctx.room.name,
        )

        if conversation is None:
            raise RuntimeError(
                f"No database conversation found for room: {ctx.room.name}"
            )

        conversation_id = conversation.id

    print(
        f"Database conversation found: {conversation_id}",
        flush=True,
    )
    # 1. Create an audio source for assistant speech
    audio_source = rtc.AudioSource(
        sample_rate=24000,
        num_channels=1,
    )

    # 2. Create an outgoing audio track
    audio_track = rtc.LocalAudioTrack.create_audio_track(
        "assistant-voice",
        audio_source,
    )

    # Keep references to active microphone-processing tasks
    audio_tasks = set()

    # 3. Handle incoming microphone audio
    @ctx.room.on("track_subscribed")
    def on_track_subscribed(track: rtc.Track, *_):

        if track.kind == rtc.TrackKind.KIND_AUDIO:

            print(
                "Microphone track subscribed!",
                flush=True,
            )

            audio_task = asyncio.create_task(
                read_audio(
                    track,
                    audio_source,
                    conversation_id,
                )
            )

            audio_tasks.add(audio_task)
            audio_task.add_done_callback(audio_tasks.discard)


    async def cleanup_audio_tasks():
        print("LiveKit job shutting down. Cancelling audio tasks...", flush=True)

        tasks_to_cancel = list(audio_tasks)

        for task in tasks_to_cancel:
            task.cancel()

        if tasks_to_cancel:
            await asyncio.gather(
                *tasks_to_cancel,
                return_exceptions=True,
            )

        print("All microphone-processing tasks stopped.", flush=True)


    ctx.add_shutdown_callback(cleanup_audio_tasks)

    @ctx.room.on("data_received")
    def on_data_received(packet: rtc.DataPacket):
        message = packet.data.decode("utf-8").strip()

        print(f"DATA RECEIVED: {message}", flush=True)

        if message == "ping":
            asyncio.create_task(
                ctx.room.local_participant.publish_data(
                    "pong",
                    reliable=True,
                )
            )
    # 4. Connect to LiveKit
    await ctx.connect(
        auto_subscribe=AutoSubscribe.AUDIO_ONLY
    )

    # 5. Publish assistant audio track
    await ctx.room.local_participant.publish_track(audio_track)

    print("Assistant audio track published!", flush=True)
    print("Agent connected successfully!", flush=True)
    print("Waiting for microphone audio...", flush=True)

# --------------------------------------------------
# 7. Run the agent
# --------------------------------------------------

if __name__ == "__main__":
    cli.run_app(server)
