"""One JSON object per line on stdout.

Names, messages, tokens and addresses must never be logged. Exceptions are
reduced to their type and code locations, because their text can quote data.
"""

import json
import logging
import os
import sys
import traceback
from datetime import UTC, datetime

FIELDS = ("requestId", "method", "route", "status", "durationMs", "errorType")

log = logging.getLogger("shoutout")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "service": "shoutout-wall",
            "environment": os.environ.get("ENVIRONMENT", "production"),
            "message": record.getMessage(),
        }
        for field in FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                entry[field] = value
        if record.exc_info and record.exc_info[0]:
            entry["errorType"] = record.exc_info[0].__name__
            entry["stack"] = [
                f"{frame.filename}:{frame.lineno} {frame.name}"
                for frame in traceback.extract_tb(record.exc_info[2])[-12:]
            ]
        return json.dumps(entry, ensure_ascii=False)


def configure() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    for name in ("shoutout", "uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers = [handler] if name != "uvicorn.error" else []
        logger.setLevel(logging.INFO)
        logger.propagate = name == "uvicorn.error"
    # Uvicorn's access log prints client addresses; RequestLog replaces it.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False
