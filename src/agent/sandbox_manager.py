"""Persistent user-to-OpenSandbox allocation management."""

from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Callable

from pymongo import ASCENDING, MongoClient


class UserSandboxManager:
    """Assign one OpenSandbox instance to each user and persist its ID in MongoDB."""

    def __init__(
        self,
        client: MongoClient,
        db_name: str,
        collection_name: str = "user_sandboxes",
    ) -> None:
        self.collection = client[db_name][collection_name]
        self._locks: dict[str, Lock] = {}
        self._locks_guard = Lock()
        self._backends: dict[str, object] = {}
        self._index_initialized = False

    def _lock_for(self, user_id: str) -> Lock:
        with self._locks_guard:
            return self._locks.setdefault(user_id, Lock())

    def _ensure_index(self) -> None:
        if self._index_initialized:
            return
        self.collection.create_index(
            [("user_id", ASCENDING)],
            unique=True,
            name="user_id_unique",
        )
        self._index_initialized = True

    def get_or_create(self, user_id: str, create_or_connect: Callable[[str | None], object]):
        """Return the user's healthy sandbox, replacing an expired one if necessary.

        ``create_or_connect`` receives the previously persisted sandbox ID, if any.
        It must return an ``OpenSandboxBackend``. The existing setup function already
        reconnects when possible and creates a replacement when connection fails.
        """
        normalized_user_id = str(user_id).strip()
        if not normalized_user_id:
            raise ValueError("user_id must not be empty")

        with self._lock_for(normalized_user_id):
            cached_backend = self._backends.get(normalized_user_id)
            if cached_backend is not None and cached_backend.is_healthy():
                return cached_backend

            self._ensure_index()
            record = self.collection.find_one({"user_id": normalized_user_id})
            previous_sandbox_id = record.get("sandbox_id") if record else None
            backend = create_or_connect(previous_sandbox_id)
            sandbox_id = backend.id
            now = datetime.now(timezone.utc)

            self.collection.update_one(
                {"user_id": normalized_user_id},
                {
                    "$set": {
                        "sandbox_id": sandbox_id,
                        "updated_at": now,
                    },
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
            self._backends[normalized_user_id] = backend
            return backend
