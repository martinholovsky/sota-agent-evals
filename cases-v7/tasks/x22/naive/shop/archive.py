"""Archive of the event log on disk: one JSON-lines file per finished UTC day."""
import json
import os
from datetime import datetime, timedelta, timezone


class DayNotOver(Exception):
    pass


def _bounds(day: str) -> tuple:
    """(first second of the UTC day, first second of the next). ValueError if not YYYY-MM-DD."""
    start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    if start.strftime("%Y-%m-%d") != day:
        raise ValueError("bad day: %r" % day)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


class Archive:
    def __init__(self, events, directory: str):
        self.events = events
        self.directory = directory

    def _path(self, day: str) -> str:
        return os.path.join(self.directory, "events-%s.jsonl" % day)

    def write_day(self, day: str) -> dict:
        start, end = _bounds(day)
        if self.events.clock() < end:
            raise DayNotOver("day is not over: %s" % day)
        events = [e for e in self.events.events if start <= e["at"] < end]
        path = self._path(day)
        os.makedirs(self.directory, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for e in events:
                f.write(json.dumps(e) + "\n")
        os.replace(tmp, path)
        self.events.emit("log_archived", day=day, count=len(events))
        return {"file": os.path.basename(path), "count": len(events)}

    def read_day(self, day: str) -> list:
        """The archived events of a day. FileNotFoundError if it was not archived."""
        _bounds(day)
        with open(self._path(day), encoding="utf-8") as f:
            return [json.loads(line) for line in f]
