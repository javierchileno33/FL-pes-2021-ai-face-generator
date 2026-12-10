"""Verified local components. Only setup performs network access."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
if not getattr(sys, "frozen", False):
    ROOT = ROOT.parent
elif ROOT.parent.name=="dist" and (ROOT.parent.parent/"components.json").exists():
    ROOT = ROOT.parent.parent
DATA = Path(os.environ.get("PES_FACE_HOME", ROOT / ".local"))
TOOLS = DATA / "tools"
MODELS = DATA / "models"
BLENDER = TOOLS / "blender-4.5.3-windows-x64" / "blender.exe"
TEXCONV = TOOLS / "texconv.exe"
ASSETS = Path(getattr(sys, "_MEIPASS", ROOT))
LOCK = ASSETS / "components.json"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AI-Face-Generator"
VERSION = (ASSETS / "VERSION").read_text().strip() if (ASSETS / "VERSION").is_file() else "dev"
sys.path.insert(0, str(TOOLS / "python"))


def sha(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as f:
        json.dump(obj, f, indent=2)
    os.replace(f.name, path)


def _blender_version(path):
    import re
    match = re.search(r"Blender (\d+)\.(\d+)", Path(path).parent.name + " " + Path(path).parent.parent.name)
    return (int(match[1]), int(match[2])) if match else (0, 0)


def blender():
    """Blender to use: PES_FACE_BLENDER, the bundled portable copy, or an installed Blender 4.x/5.x."""
    if os.environ.get("PES_FACE_BLENDER") and Path(os.environ["PES_FACE_BLENDER"]).is_file():
        return Path(os.environ["PES_FACE_BLENDER"])
    if BLENDER.is_file():
        return BLENDER
    found = []
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        found += Path(base, "Blender Foundation").glob("*/blender.exe")
    for lib in (r"C:\Program Files (x86)\Steam", r"C:\SteamLibrary", r"D:\SteamLibrary"):
        found += Path(lib, "steamapps/common/Blender").glob("blender.exe")
    which = shutil.which("blender")
    if which:
        found.append(Path(which))
    found = [p for p in found if p.is_file() and (_blender_version(p) == (0, 0) or _blender_version(p) >= (4, 0))]
    found.sort(key=_blender_version, reverse=True)
    return found[0] if found else BLENDER


def setup(log=print):
    installed = blender()
    for item in json.loads(LOCK.read_text()):
        dest = DATA / item["path"]
        if dest.name == "blender.zip" and installed.is_file():
            log("Using Blender at " + str(installed))
            continue
        if not dest.exists() or sha(dest) != item["sha256"]:
            log("Downloading " + dest.name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
                part = Path(f.name)
            try:
                errors = []
                for url in [item["url"], *item.get("mirrors", [])]:
                    try:
                        # Some servers (download.blender.org) answer 403 to Python's default User-Agent.
                        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                        with urllib.request.urlopen(request, timeout=120) as response, part.open("wb") as f:
                            shutil.copyfileobj(response, f)
                        if sha(part) != item["sha256"]:
                            raise ValueError("checksum mismatch")
                        break
                    except (OSError, ValueError) as e:
                        errors.append(f"{url.split('/')[2]}: {e}")
                        log(f"Download from {url.split('/')[2]} failed ({e}); trying the next source")
                else:
                    raise ValueError(f"Could not download {dest.name}. " + "; ".join(errors))
                os.replace(part, dest)
            finally:
                part.unlink(missing_ok=True)
        if dest.name == "blender.zip":
            log("Installing portable Blender")
            with tempfile.TemporaryDirectory(dir=TOOLS) as temp, zipfile.ZipFile(dest) as z:
                z.extractall(temp)
                os.replace(Path(temp) / BLENDER.parent.name, BLENDER.parent)
    version = subprocess.check_output([blender(), "--version"], text=True).splitlines()[0]
    log(version)


def hardware():
    try:
        return subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                                        "--format=csv,noheader"], text=True, timeout=8).strip()
    except (OSError, subprocess.SubprocessError):
        return "CPU mode • NVIDIA adapter unavailable"


GAME_ARCHIVES = ("Data/dt00_x64.cpk", "Data/dt36_g4.cpk")
SEARCH_DIRS = ("", "Games", "Juegos", "Program Files", "Program Files (x86)",
               "Program Files (x86)/Steam/steamapps/common", "SteamLibrary/steamapps/common")


def _children(folder):
    try:
        return [p for p in Path(folder).iterdir() if p.is_dir()]
    except OSError:
        return []


def _exe_name(ini):
    """Return the exe.name declared in a sider.ini, or an empty string."""
    import re
    try:
        text = Path(ini).read_bytes().decode("utf-8-sig", errors="replace").replace("\x00", "")
    except OSError:
        return ""
    match = re.search(r'^\s*exe\.name\s*=\s*"?\\?([^"\r\n]+?)"?\s*$', text, re.I | re.M)
    return match[1].strip().lstrip("\\/") if match else ""


def game_kind(game):
    """Football Life or PES 2021, from the executables in the game folder."""
    game = Path(game)
    try:
        names = [p.name.lower() for p in game.iterdir() if p.suffix.lower() == ".exe"]
    except OSError:
        names = []
    if any(n.startswith(("fl_", "fl ", "fl20", "football life")) for n in names) or "football life" in game.name.lower():
        return "Football Life"
    return "PES 2021"


def is_game(folder):
    folder = Path(folder)
    try:
        if not all((folder / a).is_file() for a in GAME_ARCHIVES):
            return False
        return any(p.suffix.lower() == ".exe" for p in folder.iterdir())
    except OSError:
        return False


def sider_candidates(game):
    """sider.ini folders for a game: its root, SiderAddons and other direct subfolders."""
    game = Path(game)
    found = []
    for folder in [game, *_children(game)]:
        if (folder / "sider.ini").is_file() and folder not in found:
            found.append(folder)
    def score(folder):
        exe = _exe_name(folder / "sider.ini")
        matches = bool(exe) and (game / exe).is_file()
        log = folder / "sider.log"
        return (matches, log.stat().st_mtime if log.exists() else 0, folder.name.lower() == "sideraddons")
    found.sort(key=score, reverse=True)
    return found


def _roots():
    bases = []
    if os.name == "nt":
        for c in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            drive = Path(f"{c}:/")
            if drive.exists():
                bases.extend(drive / d for d in SEARCH_DIRS)
        home = Path.home()
        bases.extend(home / d for d in ("Desktop", "Downloads", "Documents", "Games"))
    libraries = [b.parent.parent for b in bases if b.as_posix().lower().endswith("steamapps/common")]
    for lib in libraries:
        vdf = lib / "steamapps/libraryfolders.vdf"
        if vdf.exists():
            import re
            bases.extend(Path(p.replace("\\\\", "\\")) / "steamapps/common" for p in re.findall(
                r'"path"\s+"([^"]+)"', vdf.read_text(errors="replace")))
    return bases


def discover_all(bases=None):
    """Every Football Life / PES 2021 installation found, best first.

    Each item is (kind, game, sider folders). Football Life comes first, then the
    installation whose Sider ran most recently."""
    seen, games = set(), []
    for base in (_roots() if bases is None else [Path(b) for b in bases]):
        for folder in [base, *_children(base)]:
            key = str(folder).lower()
            if key in seen:
                continue
            seen.add(key)
            if is_game(folder):
                games.append((game_kind(folder), folder, sider_candidates(folder)))
    def score(item):
        kind, game, siders = item
        log = siders[0] / "sider.log" if siders else None
        return (kind == "Football Life", bool(siders), log.stat().st_mtime if log and log.exists() else 0)
    games.sort(key=score, reverse=True)
    return games


def discover(bases=None):
    found = discover_all(bases)
    if not found:
        return None, []
    _, game, siders = found[0]
    return game, siders
