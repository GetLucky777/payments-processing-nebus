"""create payments and outbox

Revision ID: 4f11a141bc2c
Revises:
Create Date: 2026-12-18 19:46:47.814098
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4f11a141bc2c"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Применяет миграцию."""
    sa.Enum("pending", "succeeded", "failed", name="payment_status").create(
        op.get_bind()
    )
    sa.Enum("RUB", "USD", "EUR", name="currency").create(op.get_bind())
    op.create_table(
        "outbox",
        sa.Column("id", sa.Uuid(), nullable=False, comment="Идентификатор сообщения"),
        sa.Column(
            "queue_name",
            sa.String(length=255),
            nullable=False,
            comment="Очередь для публикации",
        ),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            comment="Тело сообщения",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Дата создания сообщения",
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Дата публикации в брокер",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
    )
    op.create_index(
        "ix_outbox_unpublished",
        "outbox",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False, comment="Идентификатор платежа"),
        sa.Column(
            "amount",
            sa.Numeric(precision=18, scale=2),
            nullable=False,
            comment="Сумма платежа",
        ),
        sa.Column(
            "currency",
            postgresql.ENUM("RUB", "USD", "EUR", name="currency", create_type=False),
            nullable=False,
            comment="Валюта платежа",
        ),
        sa.Column("description", sa.Text(), nullable=False, comment="Описание платежа"),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            comment="Дополнительные данные клиента",
        ),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending",
                "succeeded",
                "failed",
                name="payment_status",
                create_type=False,
            ),
            nullable=False,
            comment="Статус платежа",
        ),
        sa.Column(
            "idempotency_key",
            sa.String(length=255),
            nullable=False,
            comment="Ключ идемпотентности из заголовка Idempotency-Key",
        ),
        sa.Column(
            "webhook_url",
            sa.Text(),
            nullable=False,
            comment="URL для уведомления о результате обработки",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            comment="Дата создания платежа",
        ),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Дата обработки платежа",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint(
            "idempotency_key", name=op.f("uq_payments_idempotency_key")
        ),
    )


def downgrade() -> None:
    """Откатывает миграцию."""
    op.drop_table("payments")
    op.drop_index(
        "ix_outbox_unpublished",
        table_name="outbox",
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.drop_table("outbox")
    sa.Enum("RUB", "USD", "EUR", name="currency").drop(op.get_bind())
    sa.Enum("pending", "succeeded", "failed", name="payment_status").drop(op.get_bind())
