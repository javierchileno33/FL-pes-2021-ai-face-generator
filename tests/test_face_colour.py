import json
import os
from pathlib import Path
import tempfile
import time
import unittest

import numpy as np

from faceapp.face_colour import FaceColour, blend_skin, preview_image


class SkinBlend(unittest.TestCase):
    def test_match_preserves_photo_detail_and_uncovered_skin(self):
        donor = np.array([130, 100, 80])
        desired = np.array([180, 130, 110])
        native = np.tile(donor, (3, 1))
        photo = desired + np.array([[-10, -10, -10], [10, 10, 10], [0, 0, 0]])
        alpha = np.array([1, 1, 0])
        result = blend_skin(native, photo, alpha, np.ones(3), donor, desired, FaceColour(match=100))
        np.testing.assert_array_equal(result, [donor - 10, donor + 10, donor])
        custom = FaceColour(match=100, brightness=4, warmth=8, target="#967864")
        result = blend_skin(native, photo, alpha, np.ones(3), donor, desired, custom)
        np.testing.assert_array_equal(result, [[150, 114, 88], [170, 134, 108], donor])

    def test_softness_feathers_only_the_transition(self):
        native = np.full((3, 3), 80)
        photo = np.full((3, 3), 180)
        reference = np.full(3, 80)
        edge = np.array([0, .5, 1])
        def result(softness):
            return blend_skin(native, photo, np.ones(3), edge, reference, reference, FaceColour(softness=softness))
        np.testing.assert_array_equal(result(0), photo)
        np.testing.assert_array_equal(result(100)[:, 0], [80, 130, 180])

    def test_rejects_invalid_controls(self):
        for values in ({"match": 101}, {"softness": -1}, {"brightness": True},
                       {"warmth": 31}, {"target": "bad"}, {"target": 0}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                FaceColour.from_dict(values)


@unittest.skipUnless(os.environ.get("PES_TEST_PHOTO"), "Set PES_TEST_PHOTO to a local test portrait")
class FaceColourDesktop(unittest.TestCase):
    def test_preview_sample_apply_and_export(self):
        from PySide6 import QtCore, QtGui, QtTest, QtWidgets
        from faceapp.library import items
        from faceapp.runtime import sha
        from faceapp.surface import render, surfaces
        from faceapp.ui import Window

        rows = items()
        if not rows:
            self.skipTest("Import a native head first")
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        window = Window(first_launch=False)
        self.addCleanup(window.close)
        window.hair = next((r for r in rows if r["player"] == "100094"), rows[0])["key"]
        source = Path(os.environ["PES_TEST_PHOTO"])
        source_hash = sha(source)

        def wait_worker():
            end = time.monotonic() + 240
            while window.proc and time.monotonic() < end:
                QtTest.QTest.qWait(100)
            self.assertIsNone(window.proc, window.logs.toPlainText())

        def export():
            window.gen.click()
            wait_worker()
            result = window.last
            self.assertTrue(result, window.logs.toPlainText())
            return Path(result["package"])

        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "exports"
            window.config = dict(ready=True, sider="", export=str(destination))
            window.show()
            self.assertFalse(window.face_colour_button.isEnabled())
            window.photos.dropped.emit([str(source)])
            window.res.setCurrentText("1024")
            window.face_colour_button.click()
            wait_worker()
            dialog = getattr(window, "colour_dialog", None)
            self.assertIsNotNone(dialog, window.logs.toPlainText())
            self.assertFalse(destination.exists())
            self.assertFalse(window.pid.text())
            original = dialog.image.pixmap().toImage().copy()
            layers = dialog.layers
            ys, xs = np.nonzero(layers["skin"])
            exposed = np.flatnonzero(layers["alpha"] == 0)
            self.assertGreater(exposed.size, 0)
            point = exposed[np.argmax(ys[exposed])]
            y, x = int(ys[point]), int(xs[point])
            dialog.sample_button.click()
            QtTest.QTest.mouseClick(dialog.image, QtCore.Qt.MouseButton.LeftButton,
                                    pos=QtCore.QPoint(x, y))
            self.assertEqual(dialog.target, "#%02x%02x%02x" % tuple(layers["background"][y, x]))
            self.assertEqual(dialog.sliders["match"].value(), 100)
            dialog.sliders["softness"].setValue(80)
            dialog.sliders["brightness"].setValue(12)
            self.assertNotEqual(dialog.image.pixmap().toImage(), original)
            dialog.original.click()
            self.assertEqual(dialog.image.pixmap().toImage(), original)
            adjusted = dialog.values()
            dialog.reset()
            self.assertEqual(dialog.values(), FaceColour())
            self.assertEqual(dialog.image.pixmap().toImage(), original)
            dialog.reject()
            self.assertEqual(window.face_colour, FaceColour())
            window.pid.setText("4294901111")
            baseline = export()

            window.face_colour_button.click()
            wait_worker()
            dialog = window.colour_dialog
            dialog.set_target(QtGui.QColor(adjusted.target))
            dialog.sliders["softness"].setValue(adjusted.softness)
            dialog.sliders["brightness"].setValue(adjusted.brightness)
            dialog.accept()
            self.assertEqual(window.face_colour, adjusted)
            edited = export()
            self.assertNotEqual(edited, baseline)
            report = json.loads((Path(window.last["output"]) / "validation.json").read_text())
            self.assertEqual(report["face_colour"], adjusted.values())
            self.assertFalse(window.last["installed"])
            parts = surfaces(edited)
            skin = {p.tex.relative_to(edited) for p in parts if p.skin}
            def digests(path):
                return {f.relative_to(path): sha(f) for f in path.rglob("*") if f.is_file()}
            before, after = digests(baseline), digests(edited)
            self.assertEqual(before.keys(), after.keys())
            self.assertEqual({f for f in before if before[f] != after[f]}, skin)
            rendered = render(parts, size=layers["skin"].shape[0], yaw=12)[0]
            projected = ys[layers["alpha"] > .5], xs[layers["alpha"] > .5]
            expected = preview_image(layers, adjusted)
            difference = abs(rendered[projected].astype(float) - expected[projected])
            self.assertLess(np.mean(difference), 16)
            self.assertEqual(sha(source), source_hash)


class Likeness(unittest.TestCase):
    def test_harmonise_carries_photo_tone_beyond_the_face(self):
        import cv2
        from faceapp.bake import harmonise
        native = np.full((128, 128, 3), [200, 160, 140], np.uint8)
        photo = np.zeros((128, 128, 3), np.float32)
        alpha = np.zeros((128, 128), np.float32)
        photo[40:90, 40:90] = [150, 100, 80]
        alpha[40:90, 40:90] = .94
        gain = harmonise(native, photo, alpha, np.ones((128, 128), bool), work=64)
        toned = (native + 8.) * np.exp(gain) - 8
        # Inside the face the native layer already matches the photo, and far skin follows it.
        np.testing.assert_allclose(toned[64, 64], [150, 100, 80], atol=4)
        np.testing.assert_allclose(toned[5, 5], [150, 100, 80], atol=12)
        step = np.abs(np.diff(toned[64, :, 0])).max()
        self.assertLess(step, 6)

    def test_black_hair_colour_reaches_black(self):
        from faceapp import pipeline
        img = np.full((8, 8, 4), 255, np.uint8)
        img[:, :, :3] = 128
        stored = {}
        pipeline.read_texture = lambda path: __import__("PIL.Image").Image.fromarray(img)
        pipeline.write_texture = lambda path, image: stored.setdefault("img", np.array(image))
        part = type("P", (), dict(hair=True, tex="hair"))()
        pipeline.tint([part], [0, 0, 0], {"hair"})
        self.assertLess(stored["img"][0, 0, :3].max(), 25)


class HairColour(unittest.TestCase):
    def test_recolour_keeps_strand_structure(self):
        from faceapp.haircolour import recolour, clean
        img = np.zeros((16, 16, 4), np.uint8)
        img[:, :, :3] = 120
        img[::2, :, :3] = 200
        img[:, :, 3] = 255
        black = recolour(img, "#0f0d0c")
        self.assertLess(black[1, 1, :3].max(), 30)
        self.assertGreater(black[0, 0, 0], black[1, 1, 0])
        blond = recolour(img, "#c8a45c")
        self.assertGreater(blond[0, 0, 0], 150)
        silver = recolour(img, "#0f0d0c", grey=100)
        self.assertGreater(silver[1, 1, 0], black[1, 1, 0] + 50)
        same = recolour(img, None, brightness=0)
        self.assertLess(abs(int(same[1, 1, 0]) - 120), 40)
        self.assertIsNone(clean({"colour": None, "brightness": 0, "grey": 0, "scale": 1, "height": 0}))
        with self.assertRaises(ValueError):
            clean({"colour": "bad"})
        with self.assertRaises(ValueError):
            clean({"colour": None, "scale": 1.5})
