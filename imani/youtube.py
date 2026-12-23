"""Upload to YouTube with the official YouTube Data API v3 (plain HTTPS, no extra libraries).

Needs three secrets, made once with get_token.py:
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
"""
import json
import os
import time
from pathlib import Path

import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"


class YouTube:
    def __init__(self):
        self.client_id = os.environ["YT_CLIENT_ID"]
        self.client_secret = os.environ["YT_CLIENT_SECRET"]
        self.refresh_token = os.environ["YT_REFRESH_TOKEN"]
        self._token, self._exp = None, 0

    # ---------- auth ----------
    def token(self):
        if self._token and time.time() < self._exp - 60:
            return self._token
        r = requests.post(TOKEN_URL, data={
            "client_id": self.client_id, "client_secret": self.client_secret,
            "refresh_token": self.refresh_token, "grant_type": "refresh_token",
        }, timeout=30)
        if r.status_code == 400 and "invalid_grant" in r.text:
            raise RuntimeError(
                "YouTube login expired (invalid_grant). Run get_token.py again and update YT_REFRESH_TOKEN. "
                "Tip: set the OAuth consent screen to 'In production' so it stops expiring every 7 days."
            )
        r.raise_for_status()
        j = r.json()
        self._token, self._exp = j["access_token"], time.time() + j.get("expires_in", 3600)
        return self._token

    def _h(self, extra=None):
        h = {"Authorization": f"Bearer {self.token()}"}
        h.update(extra or {})
        return h

    # ---------- upload ----------
    def upload_video(self, path, body):
        path = Path(path)
        size = path.stat().st_size
        r = requests.post(
            f"{UPLOAD}/videos?uploadType=resumable&part=snippet,status&notifySubscribers=true",
            headers=self._h({"Content-Type": "application/json; charset=UTF-8",
                             "X-Upload-Content-Type": "video/mp4",
                             "X-Upload-Content-Length": str(size)}),
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"), timeout=60,
        )
        r.raise_for_status()
        session = r.headers["Location"]

        offset = 0
        for attempt in range(8):
            try:
                with open(path, "rb") as f:
                    f.seek(offset)
                    headers = self._h({"Content-Type": "video/mp4", "Content-Length": str(size - offset)})
                    if offset:
                        headers["Content-Range"] = f"bytes {offset}-{size - 1}/{size}"
                    r = requests.put(session, headers=headers, data=f, timeout=3600)
                if r.status_code in (200, 201):
                    return r.json()["id"]
                if r.status_code not in (308, 500, 502, 503, 504):
                    raise RuntimeError(f"Upload failed {r.status_code}: {r.text[:500]}")
            except requests.RequestException as e:
                print(f"[youtube] upload interrupted: {e}")
            time.sleep(min(60, 5 * 2 ** attempt))
            # ask how much arrived, then resume from there
            q = requests.put(session, headers=self._h({"Content-Range": f"bytes */{size}", "Content-Length": "0"}), timeout=60)
            if q.status_code in (200, 201):
                return q.json()["id"]
            rng = q.headers.get("Range")
            offset = int(rng.split("-")[1]) + 1 if rng else 0
        raise RuntimeError("Upload failed after retries")

    def set_thumbnail(self, video_id, jpg):
        data = Path(jpg).read_bytes()
        r = requests.post(
            f"{UPLOAD}/thumbnails/set?videoId={video_id}&uploadType=media",
            headers=self._h({"Content-Type": "image/jpeg"}), data=data, timeout=120,
        )
        if r.status_code == 403:
            print("[youtube] thumbnail refused (403). Verify the channel by phone at youtube.com/verify "
                  "to unlock custom thumbnails.")
            return False
        r.raise_for_status()
        return True

    def add_to_playlist(self, video_id, playlist_id):
        r = requests.post(
            f"{API}/playlistItems?part=snippet",
            headers=self._h({"Content-Type": "application/json"}),
            json={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
            timeout=60,
        )
        r.raise_for_status()

    def set_privacy(self, video_id, privacy="private"):
        """Make a video private/unlisted/public (clears any scheduled publish time)."""
        st = self.status(video_id)
        if not st:
            raise RuntimeError(f"video {video_id} not found")
        st = {k: v for k, v in st.items() if k in ("embeddable", "license", "publicStatsViewable",
                                                    "selfDeclaredMadeForKids", "containsSyntheticMedia")}
        st["privacyStatus"] = privacy
        r = requests.put(f"{API}/videos?part=status", headers=self._h({"Content-Type": "application/json"}),
                         json={"id": video_id, "status": st}, timeout=60)
        r.raise_for_status()
        return r.json()["status"]["privacyStatus"]

    def status(self, video_id):
        r = requests.get(f"{API}/videos?part=status&id={video_id}", headers=self._h(), timeout=60)
        r.raise_for_status()
        items = r.json().get("items", [])
        return items[0]["status"] if items else {}
