"""
IDEAL KIDS Tamil – gets the 3 music files from the PRIVATE repo ideal-kids-music.
(The music licence does not allow putting the files in a public place.)

Needs the secret MUSIC_TOKEN (GitHub fine-grained token, read-only, only for ideal-kids-music).
On your own PC: if the files are already in brand/music, nothing is downloaded.
If music is missing the video is still made (voice + sound effects) and Telegram shows warning W403.
"""
import requests

from common import ROOT, env, log, warn

MUSIC_DIR = ROOT / "brand" / "music"
DEFAULT_REPO = "ajmafabu/ideal-kids-music"


def local_tracks():
    """{1: Path, 2: Path, 3: Path} for the files found in brand/music."""
    found = {}
    for n in (1, 2, 3):
        hits = sorted(MUSIC_DIR.glob(f"music{n}*.mp3"))
        if hits:
            found[n] = hits[0]
    return found


def ensure_music():
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    if len(local_tracks()) == 3:
        return local_tracks()
    token = env("MUSIC_TOKEN", False)
    repo = env("MUSIC_REPO", False) or DEFAULT_REPO
    if not token:
        warn("W403", "no MUSIC_TOKEN secret, so no background music")
        return local_tracks()
    head = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        r = requests.get(f"https://api.github.com/repos/{repo}/contents/", headers=head, timeout=60)
        if r.status_code != 200:
            warn("W403", f"music repo list HTTP {r.status_code}: {r.text[:120]}")
            return local_tracks()
        for item in r.json():
            name = item.get("name", "")
            if item.get("type") == "file" and name.lower().endswith(".mp3"):
                f = requests.get(f"https://api.github.com/repos/{repo}/contents/{name}",
                                 headers={**head, "Accept": "application/vnd.github.raw"}, timeout=180)
                if f.status_code == 200 and len(f.content) > 10000:
                    (MUSIC_DIR / name).write_bytes(f.content)
                    log(f"[music] downloaded {name} ({len(f.content) // 1024} KB)")
                else:
                    warn("W403", f"could not download {name} (HTTP {f.status_code})")
    except Exception as e:
        warn("W403", f"music download failed: {e}")
    tracks = local_tracks()
    if len(tracks) < 3:
        warn("W403", f"only {len(tracks)} of 3 music files found")
    return tracks
