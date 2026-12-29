"""Request counters behind the usage limits, one row per bucket and time window."""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class UsageCounter(Base):
    __tablename__ = "usage_counters"

    bucket: Mapped[str] = mapped_column(sa.String(100), primary_key=True)
    window_start: Mapped[int] = mapped_column(sa.BigInteger(), primary_key=True)
    count: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
