"""Football Life / PES 2021 folder detection with throwaway folder trees."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from faceapp.runtime import discover, discover_all, game_kind, is_game, sider_candidates


def make_game(root, exe, sider_dir=None, exe_line=None):
    root.mkdir(parents=True)
    (root/exe).write_bytes(b"")
    (root/"Data").mkdir()
    for name in ("dt00_x64.cpk","dt36_g4.cpk"):
        (root/"Data"/name).write_bytes(b"")
    if sider_dir is not None:
        folder = root/sider_dir if sider_dir else root
        folder.mkdir(exist_ok=True)
        (folder/"sider.ini").write_text("[sider]\n"+(f'exe.name = "{exe_line}"\n' if exe_line else ""))
    return root


class Discovery(unittest.TestCase):
    def test_football_life_with_sideraddons(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fl = make_game(base/"SP Football Life 2027","FL_2027.exe","SiderAddons","\\FL_2027.exe")
            (fl/"FL 2027 start.exe").write_bytes(b"")
            game, siders = discover([base])
            self.assertEqual(game, fl)
            self.assertEqual(siders, [fl/"SiderAddons"])
            self.assertEqual(game_kind(fl), "Football Life")

    def test_prefers_football_life_over_pes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            pes = make_game(base/"steam/eFootball PES 2021","PES2021.exe","","\\PES2021.exe")
            (pes/"sider.log").write_text("x")
            fl = make_game(base/"games/FL","FL_2027.exe","SiderAddons")
            found = discover_all([base/"steam", base/"games"])
            self.assertEqual([g for _,g,_ in found], [fl, pes])
            self.assertEqual(found[1][0], "PES 2021")

    def test_sider_matching_exe_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = make_game(Path(tmp)/"g","FL_2027.exe","SiderAddons","\\FL_2027.exe")
            (game/"old").mkdir()
            (game/"old/sider.ini").write_text('[sider]\nexe.name = "\\PES2021.exe"\n')
            (game/"old/sider.log").write_text("newer")
            self.assertEqual(sider_candidates(game)[0], game/"SiderAddons")

    def test_not_a_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"x"
            (folder/"Data").mkdir(parents=True)
            self.assertFalse(is_game(folder))
            self.assertEqual(discover([Path(tmp)]), (None, []))
            self.assertFalse(is_game(""))


try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class SetupDialogDetection(unittest.TestCase):
    def test_choosing_game_fills_sider(self):
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        from PySide6 import QtWidgets as W
        from faceapp import runtime
        from faceapp.ui import SetupDialog
        app = W.QApplication.instance() or W.QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            fl = make_game(Path(tmp)/"SP Football Life 2027","FL_2027.exe","SiderAddons","\\FL_2027.exe")
            original = runtime.discover_all
            runtime.discover_all = lambda bases=None: original([Path(tmp)])
            try:
                dlg = SetupDialog(None,{})
                self.assertEqual(Path(dlg.fields["game"].text()), fl)
                self.assertEqual(Path(dlg.fields["sider"].text()), fl/"SiderAddons")
                self.assertIn("Football Life", dlg.detected.text())
                dlg.fields["game"].setText("")
                dlg.fields["sider"].setText("")
                dlg.fields["game"].setText(str(fl))
                dlg.game_changed()
                self.assertEqual(Path(dlg.fields["sider"].text()), fl/"SiderAddons")
                dlg.deleteLater()
            finally:
                runtime.discover_all = original
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
