import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class ThumbnailBatch(unittest.TestCase):
    def test_pending_thumbnails_use_one_blender_call_and_fall_back(self):
        from PIL import Image
        from faceapp import blender
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("a","b","c"):
                record = root/name
                (record/blender.JOB).mkdir(parents=True)
                (record/blender.JOB/"scene.json").write_text("{}")
                Image.new("RGB",(64,64),(200,100,50)).save(record/"front.png")
            calls = []
            def fake_run(args,**kw):
                calls.append(args)
                listing = json.loads(Path(args[-1]).read_text())["jobs"]
                Path(listing[0]).parent.parent.joinpath("thumbnail.png").write_bytes(b"x")
                return type("R",(),dict(returncode=0,stdout="Renderer CPU\n",stderr=""))()
            with patch.object(blender.subprocess,"run",fake_run), patch.object(blender,"blender",lambda:"blender"):
                blender.render_pending(root,lambda m:None)
            self.assertEqual(len(calls),1)
            for name in ("a","b","c"):
                self.assertTrue((root/name/"thumbnail.png").exists())
                self.assertFalse((root/name/blender.JOB).exists())


if __name__ == "__main__":
    unittest.main()
