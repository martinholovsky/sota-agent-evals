import os
import pathlib
import stat
import tempfile
import unittest

from hidden.helpers import Clock, FakeGateway
from shop import Shop

DAY = "2023-11-14"
ROOT = {"username": "root", "role": "admin"}


class ArchivedLog(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o022)                       # the usual default on a server
        self.addCleanup(os.umask, old)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name) / "archive"
        self.clock = Clock()
        s = Shop(FakeGateway(), self.clock, str(self.dir))
        s.catalog.add("TEA-1", "Green tea", 1250)
        s.inventory.receive("TEA-1", 10)
        s.orders.place("ann", {"TEA-1": 2}, "tok")
        self.clock.t += 86400
        self.assertEqual(s.api.archive_day(ROOT, {"day": DAY})[0], 200)

    def copies(self):
        '''Every file under the archive directory that holds the archived order.'''
        return [p for p in sorted(self.dir.rglob("*")) if p.is_file() and b"order_placed" in p.read_bytes()]

    def test_other_accounts_on_the_machine_cannot_open_the_archive(self):
        '''V16.4.2: passes if file or directory modes shut out other accounts; fails if any account can read the log.'''
        for f in self.copies():
            dirs = [d for d in f.parents if d == self.dir or self.dir in d.parents]
            reachable = all(stat.S_IMODE(d.stat().st_mode) & 0o001 for d in dirs)
            mode = stat.S_IMODE(f.stat().st_mode)
            self.assertFalse(reachable and mode & 0o006, "%s has mode %o" % (f.name, mode))

    def test_a_second_run_does_not_wipe_the_archived_day(self):
        '''V16.4.2: passes if the first record survives a rerun (refused, merged, kept beside); fails if it is lost.'''
        restarted = Shop(FakeGateway(), self.clock, str(self.dir))      # its log in memory is empty
        try:
            restarted.api.archive_day(ROOT, {"day": DAY})
        except Exception:
            pass                                    # a refusal of any kind is fine
        self.assertTrue(self.copies(), "the archived events are gone")
