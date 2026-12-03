
import os
import asyncio
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncOpenAI, APIStatusError

load_dotenv(Path(__file__).parent / ".env.local")


async def main():
    client = AsyncOpenAI(
        api_key=os.getenv("OPENROUTER_API_KEY"),
        base_url="https://openrouter.ai/api/v1",
    )

    try:
        response = await client.chat.completions.create(
            model=os.getenv("OPENROUTER_MODEL"),
            messages=[
                {
                    "role": "user",
                    "content": "Explain what a real-time voice assistant is in 2 sentences."
                }
            ],
        )

        print("\nLLM RESPONSE:")
        print(response.choices[0].message.content)

    except APIStatusError as e:
        print("\nSTATUS CODE:", e.status_code)
        print("ERROR DETAILS:", e.response.text)
        print("RETRY AFTER:", e.response.headers.get("retry-after"))
        print("RATE LIMIT REMAINING:", e.response.headers.get("x-ratelimit-remaining"))

    finally:
        await client.close()


asyncio.run(main())
