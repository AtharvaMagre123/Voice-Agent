
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Conversation, Message


async def get_or_create_user(
    session: AsyncSession,
    auth_user_id: str,
) -> User:
    """
    Retrieve an existing user or create a new one
    using their Supabase Auth user ID.
    """

    statement = (
        insert(User)
        .values(auth_user_id=auth_user_id)
        .on_conflict_do_nothing(
            index_elements=[User.auth_user_id]
        )
    )

    await session.execute(statement)

    result = await session.execute(
        select(User).where(
            User.auth_user_id == auth_user_id
        )
    )

    user = result.scalar_one()

    return user



async def create_conversation(
    session: AsyncSession,
    user_id,
    livekit_room_id: str,
) -> Conversation:
    """
    Create a new conversation linked to a user
    and a LiveKit room.
    """

    conversation = Conversation(
        user_id=user_id,
        livekit_room_id=livekit_room_id,
    )

    session.add(conversation)

    await session.flush()

    return conversation

async def get_conversation_by_room_id(
    session: AsyncSession,
    livekit_room_id: str,
) -> Conversation | None:
    """
    Retrieve a conversation using its LiveKit room ID.
    """

    result = await session.execute(
        select(Conversation).where(
            Conversation.livekit_room_id == livekit_room_id
        )
    )

    return result.scalar_one_or_none()
async def save_message(
    session: AsyncSession,
    conversation_id,
    role: str,
    content: str,
) -> Message:
    """
    Save a user or assistant message
    inside an existing conversation.
    """

    if role not in ("user", "assistant"):
        raise ValueError("Role must be 'user' or 'assistant'")

    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
    )

    session.add(message)

    await session.flush()

    return message


async def get_conversation_history(
    session: AsyncSession,
    conversation_id,
    limit: int = 20,
) -> list[Message]:
    """
    Retrieve the most recent messages from a conversation
    in chronological order.
    """

    if limit < 1:
        raise ValueError("Limit must be at least 1")

    result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(
            Message.created_at.desc(),
            Message.id.desc(),
        )
        .limit(limit)
    )

    messages = list(result.scalars().all())

    messages.reverse()

    return messages

