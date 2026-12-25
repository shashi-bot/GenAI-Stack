"""Give existing untitled chats the first question as their title.

Revision ID: 2b1c3d4e5f60
Revises: 1a0b2c3d4e5f
"""

from alembic import op
import sqlalchemy as sa

revision = "2b1c3d4e5f60"
down_revision = "1a0b2c3d4e5f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = op.get_bind()
    chats = db.execute(sa.text("SELECT id FROM chat_sessions WHERE title = 'New chat'"))
    for (chat_id,) in chats:
        question = db.execute(sa.text(
            "SELECT content FROM chat_messages WHERE session_id = :id AND role = 'user' "
            "ORDER BY id LIMIT 1"
        ), {"id": chat_id}).scalar()
        if question:
            text = " ".join(question.split())
            title = text if len(text) <= 60 else text[:59].rstrip() + "…"
            db.execute(sa.text("UPDATE chat_sessions SET title = :title WHERE id = :id"),
                       {"title": title, "id": chat_id})


def downgrade() -> None:
    # The original title cannot be distinguished from a user-entered title.
    pass
