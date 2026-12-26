"""Krans Instagram poster. Reads schedule.json, posts the next due carousel to @krans.is.
The token comes only from the GitHub secret IG_TOKEN. Nothing here prints it."""
import json, os, sys, time, datetime, urllib.request, urllib.parse

IG_USER = os.environ.get("IG_USER_ID", "17841477904277056")
TOKEN = os.environ["IG_TOKEN"].strip()
API = "https://graph.facebook.com/v24.0"
RAW = "https://raw.githubusercontent.com/MaxTrinnity/krans-social/main/img"
MODE = os.environ.get("MODE", "scheduled")      # scheduled | check | post_id
POST_ID = os.environ.get("POST_ID", "").strip()

def call(method, path, **params):
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace").replace(TOKEN, "***")
        sys.exit(f"API error {e.code} on {path}: {body}")

def wait_ready(cid, tries=30):
    for _ in range(tries):
        r = call("GET", cid, fields="status_code,status"); s = r.get("status_code")
        if s == "FINISHED": return
        if s in ("ERROR", "EXPIRED"): sys.exit(f"Container {cid} status {s}: {r.get('status')}")
        time.sleep(5)
    sys.exit(f"Container {cid} not ready in time")

VID = os.environ.get("VIDEO_BASE", "https://maxtrinnity.github.io/krans-social/vid")

def publish_reel(item):
    c = call("POST", f"{IG_USER}/media", media_type="REELS", video_url=f"{VID}/{item['video']}",
             caption=item["caption"], share_to_feed="true", thumb_offset=str(item.get("cover_ms", 1500)))
    wait_ready(c["id"], tries=90)   # video processing can take a few minutes
    p = call("POST", f"{IG_USER}/media_publish", creation_id=c["id"])
    return p["id"]

def publish(item):
    if item.get("type") == "reel": return publish_reel(item)
    kids = []
    for name in item["slides"]:
        r = call("POST", f"{IG_USER}/media", image_url=f"{RAW}/{item.get('dir', item['id'])}/{name}", is_carousel_item="true")
        kids.append(r["id"])
    for k in kids: wait_ready(k)
    c = call("POST", f"{IG_USER}/media", media_type="CAROUSEL", children=",".join(kids), caption=item["caption"])
    wait_ready(c["id"])
    p = call("POST", f"{IG_USER}/media_publish", creation_id=c["id"])
    return p["id"]

sched = json.load(open("schedule.json"))
posted = json.load(open("posted.json")) if os.path.exists("posted.json") else {}

if MODE == "check":
    me = call("GET", IG_USER, fields="username,media_count")
    lim = call("GET", f"{IG_USER}/content_publishing_limit", fields="quota_usage,config")
    print(f"Token works. Account: @{me.get('username')} · posts: {me.get('media_count')} · publishing limit: {lim}")
    try:
        d = call("GET", "debug_token", input_token=TOKEN).get("data", {})
        exp = d.get("data_access_expires_at"); tex = d.get("expires_at")
        f = lambda t: "never" if not t else datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d")
        print(f"Token type: {d.get('type')} · token expires: {f(tex)} · data access expires: {f(exp)}")
    except SystemExit as e:
        print("Could not read token expiry:", e)
    nxt = [s for s in sched if s["id"] not in posted]
    print(f"{len(posted)} posted, {len(nxt)} waiting. Next: {nxt[0]['id']} on {nxt[0]['date']}" if nxt else "Nothing waiting.")
    sys.exit(0)

if MODE == "reel_test":
    rid = POST_ID or "R02"
    item = next(s for s in sched if s["id"] == rid)
    url = f"{VID}/{item['video']}"
    print(f"Test only (nothing is published): asking Instagram to fetch {url}")
    c = call("POST", f"{IG_USER}/media", media_type="REELS", video_url=url, caption="test", share_to_feed="false")
    wait_ready(c["id"], tries=90)
    print(f"OK: Instagram downloaded and processed {rid}. Container {c['id']} was NOT published and expires by itself.")
    sys.exit(0)

today = datetime.date.today().isoformat()
if MODE == "post_id":
    due = [s for s in sched if s["id"] == POST_ID]
else:
    due = [s for s in sched if s["id"] not in posted and s["date"] <= today]
    # GitHub's timer is often hours late, so the workflow tries many times a day.
    # At most one post before 19:00 UTC and two in total per day.
    done_today = sum(1 for v in posted.values() if v.get("posted_at", "").startswith(today))
    allowed = 2 if datetime.datetime.utcnow().hour >= 19 else 1
    if done_today >= allowed:
        print(f"Already posted {done_today} today; nothing more for now."); sys.exit(0)
if not due:
    print(f"Nothing due on {today}."); sys.exit(0)
item = due[0]
if item["id"] in posted and MODE != "post_id":
    print("Already posted."); sys.exit(0)
print(f"Posting {item['id']} ({item['date']}): {item['title']} · " + ("Reel" if item.get("type")=="reel" else f"{len(item['slides'])} slides"))
media_id = publish(item)
posted[item["id"]] = {"media_id": media_id, "posted_at": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z"}
json.dump(posted, open("posted.json", "w"), indent=1)
print(f"Done. Instagram media id {media_id}")
