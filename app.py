import os, time, requests
from flask import Flask, request, redirect, render_template, session, send_from_directory
from dotenv import load_dotenv
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-me")
UPLOADS = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOADS, exist_ok=True)
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
REDIRECT = os.getenv("PUBLIC_URL", "http://localhost:5000").rstrip("/") + "/youtube/callback"

def make_flow():
    return Flow.from_client_secrets_file(
        "client_secret.json", scopes=SCOPES, redirect_uri=REDIRECT)

@app.route("/")
def index():
    return render_template("index.html",
        yt_connected="yt_creds" in session, result=session.pop("result", None))

@app.route("/youtube/login")
def youtube_login():
    flow = make_flow()
    url, state = flow.authorization_url(access_type="offline", prompt="consent")
    session["state"] = state
    return redirect(url)

@app.route("/youtube/callback")
def youtube_callback():
    flow = make_flow()
    flow.fetch_token(authorization_response=request.url.replace("http://", "https://"))
    c = flow.credentials
    session["yt_creds"] = {"token": c.token, "refresh_token": c.refresh_token,
        "token_uri": c.token_uri, "client_id": c.client_id,
        "client_secret": c.client_secret, "scopes": list(c.scopes)}
    return redirect("/")

@app.route("/files/<name>")
def files(name):
    return send_from_directory(UPLOADS, name)

def post_youtube(path, title, caption):
    creds = Credentials(**session["yt_creds"])
    yt = build("youtube", "v3", credentials=creds)
    body = {"snippet": {"title": title[:95], "description": caption + "\n\n#Shorts",
            "categoryId": "22"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    media = MediaFileUpload(path, mimetype="video/*", resumable=True)
    r = yt.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    return "YouTube done: https://youtube.com/shorts/" + r["id"]

def post_instagram(filename, caption):
    ig = os.getenv("IG_USER_ID"); tok = os.getenv("IG_TOKEN")
    video_url = os.getenv("PUBLIC_URL").rstrip("/") + "/files/" + filename
    base = "https://graph.facebook.com/v19.0/"
    r = requests.post(base + ig + "/media", data={"media_type": "REELS",
        "video_url": video_url, "caption": caption, "access_token": tok}).json()
    if "id" not in r:
        return "Instagram failed: " + str(r)
    cid = r["id"]
    for _ in range(30):
        s = requests.get(base + cid, params={"fields": "status_code",
            "access_token": tok}).json()
        if s.get("status_code") == "FINISHED": break
        if s.get("status_code") == "ERROR": return "Instagram processing error"
        time.sleep(5)
    p = requests.post(base + ig + "/media_publish",
        data={"creation_id": cid, "access_token": tok}).json()
    return "Instagram done" if "id" in p else "Instagram failed: " + str(p)

@app.route("/post", methods=["POST"])
def post():
    f = request.files["video"]
    caption = request.form.get("caption", "")
    title = request.form.get("title", "My video")
    name = str(int(time.time())) + ".mp4"
    path = os.path.join(UPLOADS, name)
    f.save(path)
    out = []
    if request.form.get("yt") and "yt_creds" in session:
        try: out.append(post_youtube(path, title, caption))
        except Exception as e: out.append("YouTube failed: " + str(e))
    if request.form.get("ig"):
        try: out.append(post_instagram(name, caption))
        except Exception as e: out.append("Instagram failed: " + str(e))
    session["result"] = out
    return redirect("/")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
