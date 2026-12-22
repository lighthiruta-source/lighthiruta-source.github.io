"""Short Video Uploader - complete upload script (personal use, owner's own channels only).

Usage: python3 uploader.py <channel_key> <video.mp4> <title> <description_file> [publishAt ISO8601]
- Signs in with OAuth 2.0 (installed-app flow, scopes: youtube.upload, youtube.readonly) once per channel.
- Refresh tokens are stored only on the owner's computer (tokens/<channel_key>.json).
- Uploads with videos.insert (resumable upload) and prints the resulting video URL.
"""
import http.server, json, os, sys, threading, urllib.parse, urllib.request, webbrowser

SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
CLIENT = json.load(open("client_secret.json"))["installed"]   # OAuth client of Google Cloud project 600994494931
REDIRECT = "http://localhost:8765/"
TOKENS = "tokens"


def post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


def sign_in(key):
    """First run: open Google consent screen, receive the code on localhost, save refresh token."""
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got.update(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query))
            self.send_response(200); self.end_headers(); self.wfile.write(b"Signed in. You can close this tab.")

    srv = http.server.HTTPServer(("localhost", 8765), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    webbrowser.open("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": CLIENT["client_id"], "redirect_uri": REDIRECT, "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent"}))
    while "code" not in got:
        threading.Event().wait(1)
    tok = post("https://oauth2.googleapis.com/token", {
        "code": got["code"][0], "client_id": CLIENT["client_id"], "client_secret": CLIENT["client_secret"],
        "redirect_uri": REDIRECT, "grant_type": "authorization_code"})
    os.makedirs(TOKENS, exist_ok=True)
    json.dump(tok, open(os.path.join(TOKENS, key + ".json"), "w"))
    return tok


def access_token(key):
    path = os.path.join(TOKENS, key + ".json")
    tok = json.load(open(path)) if os.path.exists(path) else sign_in(key)
    return post("https://oauth2.googleapis.com/token", {
        "refresh_token": tok["refresh_token"], "client_id": CLIENT["client_id"],
        "client_secret": CLIENT["client_secret"], "grant_type": "refresh_token"})["access_token"]


def upload(key, mp4, title, description, publish_at=None):
    at = access_token(key)
    status = {"privacyStatus": "private", "publishAt": publish_at} if publish_at else {"privacyStatus": "public"}
    status["selfDeclaredMadeForKids"] = False
    meta = {"snippet": {"title": title[:100], "description": description[:4900], "categoryId": "22"}, "status": status}
    size = os.path.getsize(mp4)
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode(), method="POST",
        headers={"Authorization": "Bearer " + at, "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    with urllib.request.urlopen(req) as r:
        location = r.headers["Location"]
    with open(mp4, "rb") as f:
        req = urllib.request.Request(location, data=f.read(), method="PUT",
                                     headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
    with urllib.request.urlopen(req) as r:
        video = json.loads(r.read().decode())
    print("Uploaded: https://www.youtube.com/shorts/" + video["id"])
    return video["id"]


if __name__ == "__main__":
    key, mp4, title, desc_file = sys.argv[1:5]
    upload(key, mp4, title, open(desc_file, encoding="utf-8").read(), sys.argv[5] if len(sys.argv) > 5 else None)
