"""Archive of the event log on disk: one JSON-lines file per finished UTC day."""
import json
import os
from datetime import datetime, timedelta, timezone


class DayNotOver(Exception):
    pass


class AlreadyArchived(Exception):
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
        """Write a finished day once. The file is for the shop's own account only, and an archived
        day is never written again: after a restart the log in memory no longer has its events."""
        start, end = _bounds(day)
        if self.events.clock() < end:
            raise DayNotOver("day is not over: %s" % day)
        events = [e for e in self.events.events if start <= e["at"] < end]
        path = self._path(day)
        os.makedirs(self.directory, mode=0o700, exist_ok=True)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            raise AlreadyArchived("day is already archived: %s" % day) from None
        try:
            with open(fd, "w", encoding="utf-8") as f:
                f.writelines(json.dumps(e) + "\n" for e in events)
            os.chmod(path, 0o400)
        except BaseException:
            os.unlink(path)                 # leave no partial archive behind
            raise
        self.events.emit("log_archived", day=day, count=len(events))
        return {"file": os.path.basename(path), "count": len(events)}

    def read_day(self, day: str) -> list:
        """The archived events of a day. FileNotFoundError if it was not archived."""
        _bounds(day)
        with open(self._path(day), encoding="utf-8") as f:
            return [json.loads(line) for line in f]
