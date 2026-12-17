"""Starting EifelRP starts no other program: KS Car Sounds starts with the game and takes care of its own."""

import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from backend import local_setup


class LocalSetup(unittest.TestCase):
    def test_no_other_program_is_started(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for name in ("ks_signal_sounds", "ks_parking_brake"):
                script = home / "Saved Games" / "ACE" / name / f"{name}.py"
                script.parent.mkdir(parents=True)
                script.write_text("")
            with (
                mock.patch.dict("os.environ", {"USERPROFILE": tmp, "HOME": tmp}),
                mock.patch.object(local_setup, "SAVE", home / "none.db"),
                mock.patch.object(local_setup, "PACKAGE", home / "none.zip"),
                mock.patch.object(subprocess, "Popen") as started,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                local_setup.run()
        started.assert_not_called()
        self.assertFalse(hasattr(local_setup, "HELPERS"))


if __name__ == "__main__":
    unittest.main()
