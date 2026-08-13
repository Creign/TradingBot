from __future__ import annotations
"""
Declarative Base for all SQLAlchemy ORM models.

Every model file imports Base from here.  This single import point lets
Alembic discover all tables automatically via `target_metadata = Base.metadata`
in alembic/env.py — no need to import each model individually there.
"""

from sqlalchemy.orm import DeclarativeBase, declared_attr


class Base(DeclarativeBase):
    """
    Shared base class for every ORM model.

    Provides:
      - A `__tablename__` derived from the class name (snake_case, plural)
        so we never have to set it manually.
      - A consistent place to add future mixins (e.g. soft-delete, audit cols).
    """

    @declared_attr.directive
    def __tablename__(cls) -> str:
        """
        Auto-generate the table name from the class name.
        e.g. Trade -> trades, DailyPerformance -> daily_performances
        """
        import re
        # Insert underscore before each uppercase letter, then lowercase + pluralise.
        name = re.sub(r"(?<!^)(?=[A-Z])", "_", cls.__name__).lower()
        return name + "s"
