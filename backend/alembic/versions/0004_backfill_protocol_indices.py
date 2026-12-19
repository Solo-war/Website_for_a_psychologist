"""backfill ER, VR, PU indices on legacy saved_protocols

Revision ID: 0004_backfill_protocol_indices
Revises: 0003_add_auth_and_users
Create Date: 2026-12-06 18:20:00.000000

"""
from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_backfill_protocol_indices"
down_revision = "0003_add_auth_and_users"
branch_labels = None
depends_on = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

LEGACY_UNAVAILABLE_INDICES: dict[str, Any] = {
    "available": False,
    "er": None,
    "vr": None,
    "pu": None,
    "reason": "Индексы ЭР, ВР и ПУ недоступны: формулы расчёта не подтверждены в материалах проекта.",
}

_saved_protocols = sa.table(
    "saved_protocols",
    sa.column("id", sa.Integer),
    sa.column("measurements", JSON_TYPE),
    sa.column("total_duration_ms", sa.Integer),
    sa.column("indices", JSON_TYPE),
)


def _compute_backfill_indices(raw_measurements: Any, total_duration_ms: int) -> dict[str, Any] | None:
    if isinstance(raw_measurements, str):
        raw_measurements = json.loads(raw_measurements)
    if not isinstance(raw_measurements, list) or len(raw_measurements) != 5:
        return None
    by_table: dict[int, int] = {}
    for item in raw_measurements:
        if not isinstance(item, dict):
            continue
        tnum = item.get("table_number")
        dur = item.get("duration_ms")
        if isinstance(tnum, int) and isinstance(dur, int) and dur >= 0:
            by_table[tnum] = dur
    if set(by_table.keys()) != {1, 2, 3, 4, 5}:
        return None
    total = sum(by_table[n] for n in range(1, 6))
    if total <= 0 or total_duration_ms <= 0:
        return None
    t_sec = [by_table[n] / 1000.0 for n in range(1, 6)]
    er_raw = sum(t_sec) / 5.0
    return {
        "available": True,
        "er": round(er_raw, 2),
        "vr": round(t_sec[0] / er_raw, 2),
        "pu": round(t_sec[3] / er_raw, 2),
        "reason": None,
    }


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(
        sa.select(
            _saved_protocols.c.id,
            _saved_protocols.c.measurements,
            _saved_protocols.c.total_duration_ms,
            _saved_protocols.c.indices,
        )
    ).mappings().all()

    for row in rows:
        current = row["indices"]
        if isinstance(current, str):
            current = json.loads(current)
        if isinstance(current, dict) and current.get("available") is True:
            continue
        computed = _compute_backfill_indices(row["measurements"], int(row["total_duration_ms"] or 0))
        if computed is not None:
            conn.execute(
                _saved_protocols.update()
                .where(_saved_protocols.c.id == row["id"])
                .values(indices=computed)
            )


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(_saved_protocols.update().values(indices=LEGACY_UNAVAILABLE_INDICES))
