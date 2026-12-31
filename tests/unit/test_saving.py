"""Saving a file while another program has it open: Windows refuses that for a moment."""
import os
import tempfile
from unittest import mock

from helpers import Case


class Saving(Case):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "save.json")
        self.g.write_json(self.path, {"turn": 1})

    def refusing(self, times):
        """os.replace as Windows does it while a virus scanner or a report reads the file."""
        real, left = os.replace, [times]

        def replace(a, b):
            if left[0]:
                left[0] -= 1
                raise PermissionError(13, "Access is denied")
            real(a, b)
        return mock.patch.object(self.g.os, "replace", replace)

    def test_it_tries_again_when_the_file_is_open_elsewhere(self):
        with self.refusing(3), mock.patch.object(self.g.time, "sleep"):
            self.g.write_json(self.path, {"turn": 2})
        self.assertEqual(self.g.read_json(self.path, None), {"turn": 2})

    def test_it_doesnt_try_for_ever_and_the_old_save_stays(self):
        with self.refusing(10 ** 6), mock.patch.object(self.g.time, "sleep"):
            self.assertRaises(PermissionError, self.g.write_json, self.path, {"turn": 2})
        self.assertEqual(self.g.read_json(self.path, None), {"turn": 1})
