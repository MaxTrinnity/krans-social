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

def publish(item, test=False):
    if item.get("type") == "reel": return publish_reel(item)
    kids = []
    for name in item["slides"]:
        # "raw": pictures kept on another branch, so that the Pages site on main does not grow
        base = f"https://raw.githubusercontent.com/MaxTrinnity/krans-social/{item['raw']}" if item.get("raw") else RAW
        r = call("POST", f"{IG_USER}/media", image_url=f"{base}/{item.get('dir', item['id'])}/{name}", is_carousel_item="true")
        kids.append(r["id"])
    for k in kids: wait_ready(k)
    c = call("POST", f"{IG_USER}/media", media_type="CAROUSEL", children=",".join(kids), caption=item["caption"])
    wait_ready(c["id"])
    if test: return c["id"]
    p = call("POST", f"{IG_USER}/media_publish", creation_id=c["id"])
    return p["id"]

# Daily Stories: one picture a day from the "sogur" branch (kept off main so GitHub Pages stays small).
STORY_RAW = "https://raw.githubusercontent.com/MaxTrinnity/krans-social/sogur/2027"
STORY_LOG = "stories_posted.json"

def story_container(day):
    c = call("POST", f"{IG_USER}/media", media_type="STORIES", image_url=f"{STORY_RAW}/{day}.jpg")
    wait_ready(c["id"])
    return c["id"]

def daily_story(day):
    """Posts today's Story once. Never a past day's, never twice, at most 4 tries a day.
    A problem here is printed and never stops the ordinary post."""
    if not ("2027-01-01" <= day <= "2027-12-31") or datetime.datetime.utcnow().hour >= 21: return
    log = json.load(open(STORY_LOG)) if os.path.exists(STORY_LOG) else {}
    rec = log.get(day, {"tries": 0})
    if rec.get("done") or rec["tries"] >= 4: return
    rec["tries"] += 1; log[day] = rec
    save = lambda: json.dump(log, open(STORY_LOG, "w"), indent=1)
    save()
    try:
        cid = story_container(day)
    except (SystemExit, Exception) as e:
        print(f"::warning::Story {day} not posted (will try again): {e}"); return
    try:
        rec["media_id"] = call("POST", f"{IG_USER}/media_publish", creation_id=cid)["id"]; rec["done"] = True
        print(f"Story {day} posted. Media id {rec['media_id']}")
    except SystemExit as e:      # Instagram said no: safe to try again
        print(f"::warning::Story {day} not posted (will try again): {e}")
    except Exception as e:       # no answer: it may be up, so do not risk a second one
        rec["done"] = True; rec["unsure"] = True
        print(f"::warning::Story {day}: no answer from Instagram, not trying again: {type(e).__name__}")
    save()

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

if MODE == "story_test":   # test only: Instagram fetches and accepts the picture, nothing is published
    for day in (POST_ID or "2027-01-01").split(","):
        print(f"Story {day}: accepted by Instagram, container {story_container(day)} NOT published")
    sys.exit(0)

if MODE == "carousel_test":   # test only: builds the whole carousel, publishes nothing
    for pid in POST_ID.split(","):
        it = next(s for s in sched if s["id"] == pid)
        if it.get("type") == "reel": sys.exit("Use reel_test for a Reel.")
        print(f"{pid}: accepted by Instagram, container {publish(it, test=True)} NOT published")
    sys.exit(0)

today = datetime.date.today().isoformat()

if MODE == "scheduled":
    daily_story(today)
    if datetime.datetime.utcnow().hour < 9:   # the early runs are for the Story only
        print("Before 09:00: Story only."); sys.exit(0)

# by_hand posts (the Saturday fact posts): Max posts them himself with music. The script only
# steps in from 19:00 UTC on the day, and only if the post is not already on the account.
def norm(t): return "".join(ch for ch in (t or "").lower() if ch.isalnum())[:40]

def posted_by_hand(item, known):
    """The account's own copy of this post, or None. An API error stops the run (nothing is posted)."""
    media = call("GET", f"{IG_USER}/media", fields="id,caption,timestamp,media_type", limit="30").get("data", [])
    for m in media:
        if m["id"] in known: continue
        same = norm(m.get("caption")) == norm(item["caption"])   # also catches a post put up a day early
        # another carousel put up on the same day that this script did not post counts too (edited caption)
        if same or (m["media_type"] == "CAROUSEL_ALBUM" and m["timestamp"][:10] == item["date"]): return m
    return None

if MODE == "hand_check":   # test only: posts nothing, writes nothing
    it = next(s for s in sched if s["id"] == POST_ID)
    known = {v["media_id"] for k, v in posted.items() if k != POST_ID}
    print("Hand check", POST_ID, "->", posted_by_hand(it, known)); sys.exit(0)

if MODE == "scheduled":
    for it in [s for s in sched if s.get("by_hand") and s["id"] not in posted and s["date"] <= today]:
        m = posted_by_hand(it, {v["media_id"] for v in posted.values()})
        if m:
            posted[it["id"]] = {"media_id": m["id"], "posted_at": m["timestamp"][:19] + "Z", "by": "hand"}
            json.dump(posted, open("posted.json", "w"), indent=1)
            print(f"{it['id']} was already posted by hand.")
if MODE == "post_id":
    due = [s for s in sched if s["id"] == POST_ID]
else:
    due = [s for s in sched if s["id"] not in posted and s["date"] <= today
           and not (s.get("by_hand") and s["date"] == today and datetime.datetime.utcnow().hour < 19)]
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
