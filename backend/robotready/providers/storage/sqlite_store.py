"""SQLite local persistence & route audit store (Milestones M6, M8).

Uses Python's built-in `sqlite3` so zero external database server is required.
Preserves full PedestrianNetworkDataset and RobotProfile JSON including
`is_synthetic`, `dataset_mode`, `license_id`, and `null` unknowns across round-trips.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from robotready.models import (
    PedestrianNetworkDataset,
    RobotProfile,
    RouteMode,
    RouteResult,
    RouteStatus,
)


class RouteAuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audit_id: int
    recorded_at: str
    dataset_id: str
    is_synthetic: bool
    profile_id: str
    start_node: str
    end_node: str
    mode: RouteMode
    status: RouteStatus
    segment_ids: list[str]
    length_m: float | None
    cost: float | None
    rule_version: str


class RobotReadySQLiteStore:
    """Thread-safe local SQLite store for persisted datasets, profiles, and route audits."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS datasets (
                    dataset_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    dataset_mode TEXT NOT NULL,
                    is_synthetic INTEGER NOT NULL,
                    license_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    saved_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS profiles (
                    profile_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    saved_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS route_audits (
                    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recorded_at TEXT NOT NULL,
                    dataset_id TEXT NOT NULL,
                    is_synthetic INTEGER NOT NULL,
                    profile_id TEXT NOT NULL,
                    start_node TEXT NOT NULL,
                    end_node TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    segment_ids_json TEXT NOT NULL,
                    length_m REAL,
                    cost REAL,
                    rule_version TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def save_dataset(self, dataset: PedestrianNetworkDataset) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        payload_json = dataset.model_dump_json()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO datasets (
                    dataset_id, name, dataset_mode, is_synthetic,
                    license_id, payload_json, saved_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(dataset_id) DO UPDATE SET
                    name = excluded.name,
                    dataset_mode = excluded.dataset_mode,
                    is_synthetic = excluded.is_synthetic,
                    license_id = excluded.license_id,
                    payload_json = excluded.payload_json,
                    saved_at = excluded.saved_at
                """,
                (
                    dataset.dataset_id,
                    dataset.name,
                    dataset.dataset_mode.value,
                    1 if dataset.is_synthetic else 0,
                    dataset.license_id,
                    payload_json,
                    now_iso,
                ),
            )
            self._conn.commit()

    def load_dataset(self, dataset_id: str) -> PedestrianNetworkDataset | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM datasets WHERE dataset_id = ?",
                (dataset_id,),
            ).fetchone()
        if row is None:
            return None
        return PedestrianNetworkDataset.model_validate_json(row["payload_json"])

    def list_datasets(self) -> list[PedestrianNetworkDataset]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM datasets ORDER BY saved_at ASC, rowid ASC"
            ).fetchall()
        return [
            PedestrianNetworkDataset.model_validate_json(row["payload_json"])
            for row in rows
        ]

    def save_profile(self, profile: RobotProfile) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        payload_json = profile.model_dump_json()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO profiles (
                    profile_id, name, source_type, payload_json, saved_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    name = excluded.name,
                    source_type = excluded.source_type,
                    payload_json = excluded.payload_json,
                    saved_at = excluded.saved_at
                """,
                (
                    profile.id,
                    profile.name,
                    profile.source_type.value,
                    payload_json,
                    now_iso,
                ),
            )
            self._conn.commit()

    def load_profile(self, profile_id: str) -> RobotProfile | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM profiles WHERE profile_id = ?",
                (profile_id,),
            ).fetchone()
        if row is None:
            return None
        return RobotProfile.model_validate_json(row["payload_json"])

    def list_profiles(self) -> list[RobotProfile]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT payload_json FROM profiles ORDER BY rowid ASC"
            ).fetchall()
        return [
            RobotProfile.model_validate_json(row["payload_json"])
            for row in rows
        ]

    def record_route_audit(
        self,
        dataset: PedestrianNetworkDataset,
        result: RouteResult,
    ) -> RouteAuditRecord:
        now_iso = datetime.now(timezone.utc).isoformat()
        seg_json = json.dumps(result.segment_ids)
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO route_audits (
                    recorded_at, dataset_id, is_synthetic, profile_id,
                    start_node, end_node, mode, status,
                    segment_ids_json, length_m, cost, rule_version
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_iso,
                    dataset.dataset_id,
                    1 if dataset.is_synthetic else 0,
                    result.profile_id,
                    result.start_node,
                    result.end_node,
                    result.mode.value,
                    result.status.value,
                    seg_json,
                    result.length_m,
                    result.cost,
                    result.rule_version,
                ),
            )
            self._conn.commit()
            audit_id = int(cur.lastrowid)

        return RouteAuditRecord(
            audit_id=audit_id,
            recorded_at=now_iso,
            dataset_id=dataset.dataset_id,
            is_synthetic=dataset.is_synthetic,
            profile_id=result.profile_id,
            start_node=result.start_node,
            end_node=result.end_node,
            mode=result.mode,
            status=result.status,
            segment_ids=list(result.segment_ids),
            length_m=result.length_m,
            cost=result.cost,
            rule_version=result.rule_version,
        )

    def list_route_audits(self, limit: int = 50) -> list[RouteAuditRecord]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT audit_id, recorded_at, dataset_id, is_synthetic, profile_id,
                       start_node, end_node, mode, status, segment_ids_json,
                       length_m, cost, rule_version
                FROM route_audits
                ORDER BY audit_id DESC
                LIMIT ?
                """,
                (max(1, min(limit, 500)),),
            ).fetchall()
        return [
            RouteAuditRecord(
                audit_id=int(r["audit_id"]),
                recorded_at=r["recorded_at"],
                dataset_id=r["dataset_id"],
                is_synthetic=bool(r["is_synthetic"]),
                profile_id=r["profile_id"],
                start_node=r["start_node"],
                end_node=r["end_node"],
                mode=RouteMode(r["mode"]),
                status=RouteStatus(r["status"]),
                segment_ids=json.loads(r["segment_ids_json"]),
                length_m=r["length_m"],
                cost=r["cost"],
                rule_version=r["rule_version"],
            )
            for r in rows
        ]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
