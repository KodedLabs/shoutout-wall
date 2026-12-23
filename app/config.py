"""Settings, read from the environment once at startup."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    admin_token: str | None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("DATABASE_URL", "").strip(),
            # Blank counts as unset, so an empty ADMIN_TOKEN= line can never
            # become a token that an empty header would match.
            admin_token=os.environ.get("ADMIN_TOKEN", "").strip() or None,
        )
