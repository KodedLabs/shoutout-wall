"""PostgreSQL access. Every query is parameterised."""

import asyncio
import time

import asyncpg

from .logs import log

# Raised by asyncpg, or by the socket under it, when the database is unusable.
DATABASE_ERRORS = (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError)

SCHEMA = """
CREATE TABLE IF NOT EXISTS shoutouts (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL,
    message    TEXT NOT NULL,
    paper      TEXT NOT NULL,
    sticker    TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class Database:
    def __init__(self, url: str) -> None:
        self._url = url
        self._pool: asyncpg.Pool | None = None

    async def connect(self, give_up_after: float = 30.0) -> None:
        """Connect and create the schema, waiting for a database that is still starting."""
        deadline = time.monotonic() + give_up_after
        delay = 0.5
        while True:
            try:
                self._pool = await asyncpg.create_pool(
                    self._url, min_size=1, max_size=8, timeout=5, command_timeout=5
                )
                await self._pool.execute(SCHEMA)
                return
            except DATABASE_ERRORS as error:
                await self.close()
                if time.monotonic() + delay > deadline:
                    raise
                log.warning("database not ready, retrying", extra={"errorType": type(error).__name__})
                await asyncio.sleep(delay)
                delay = min(delay * 2, 4)

    async def close(self) -> None:
        pool, self._pool = self._pool, None
        if pool is None:
            return
        try:
            await asyncio.wait_for(pool.close(), 5)
        except DATABASE_ERRORS:
            pool.terminate()

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise asyncpg.InterfaceError("not connected")
        return self._pool

    async def ping(self) -> None:
        async with asyncio.timeout(2):
            await self.pool.fetchval("SELECT 1")

    async def page(self, limit: int, before: int) -> tuple[list[asyncpg.Record], int]:
        async with self.pool.acquire(timeout=3) as connection:
            # One snapshot, so the total always matches the rows.
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                rows = await connection.fetch(
                    "SELECT * FROM shoutouts WHERE id < $1 ORDER BY id DESC LIMIT $2",
                    before,
                    limit,
                )
                total = await connection.fetchval("SELECT count(*) FROM shoutouts")
        return rows, total

    async def add(self, name: str, message: str, paper: str, sticker: str) -> tuple[asyncpg.Record, int]:
        """Store a shoutout and return it with the new total."""
        async with self.pool.acquire(timeout=3) as connection, connection.transaction():
            row = await connection.fetchrow(
                "INSERT INTO shoutouts (name, message, paper, sticker) VALUES ($1, $2, $3, $4) RETURNING *",
                name,
                message,
                paper,
                sticker,
            )
            return row, await connection.fetchval("SELECT count(*) FROM shoutouts")

    async def delete(self, shoutout_id: int) -> tuple[bool, int]:
        """Delete a shoutout. Returns whether it existed, and the new total."""
        async with self.pool.acquire(timeout=3) as connection, connection.transaction():
            result = await connection.execute("DELETE FROM shoutouts WHERE id = $1", shoutout_id)
            return result == "DELETE 1", await connection.fetchval("SELECT count(*) FROM shoutouts")
