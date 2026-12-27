"""Browser notifications: one Morning Brief a day, plus optional major-launch alerts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from urllib.parse import urlsplit

from sqlalchemy import text

from backend.content_quality import ai_launch
from backend.db import Session
from backend.feed_selection import importance
from backend.morning_brief import build, prune, zone

# The server posts to these addresses, so only real browser push services are accepted.
PUSH_HOSTS = ('fcm.googleapis.com', 'updates.push.services.mozilla.com', 'web.push.apple.com')
PUSH_SUFFIXES = ('.push.services.mozilla.com', '.push.apple.com', '.notify.windows.com')
LATE_HOURS = 4          # After a long outage a "morning" notification is no longer useful.
QUIET_FROM, QUIET_UNTIL = 22, 7
MAX_ALERTS_A_DAY = 2
ALERT_FRESH_HOURS = 6
MAX_FAILURES = 8
MAX_PER_INSTALLATION = 5


def allowed_endpoint(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host = (parts.hostname or '').lower()
        return (parts.scheme == 'https' and parts.port in (None, 443) and not parts.username and not parts.password
                and (host in PUSH_HOSTS or host.endswith(PUSH_SUFFIXES)))
    except ValueError:
        return False


def _now() -> datetime:
    return datetime.now(timezone.utc)


def subscribe(ident: str, endpoint: str, p256dh: str, auth: str, tz_name: str, hour: int, launches: bool,
              now: datetime | None = None) -> None:
    now = now or _now()
    local = now.astimezone(zone(tz_name))
    # Turning this on at noon starts with tomorrow's edition.
    started = local.date().isoformat() if local.hour >= hour else None
    with Session.begin() as db:
        db.execute(text(
            'INSERT INTO push_subscriptions (endpoint,installation_id,p256dh,auth,timezone,brief_hour,launches,'
            'last_brief_day,failures,created_at,updated_at) VALUES (:endpoint,:id,:p256dh,:auth,:tz,:hour,:launches,'
            ':started,0,:stamp,:stamp) ON CONFLICT(endpoint) DO UPDATE SET installation_id=excluded.installation_id,'
            'p256dh=excluded.p256dh,auth=excluded.auth,timezone=excluded.timezone,brief_hour=excluded.brief_hour,'
            'launches=excluded.launches,failures=0,updated_at=excluded.updated_at,'
            'last_brief_day=COALESCE(excluded.last_brief_day,push_subscriptions.last_brief_day)'),
            {'endpoint': endpoint, 'id': ident, 'p256dh': p256dh, 'auth': auth, 'tz': tz_name, 'hour': hour,
             'launches': int(launches), 'started': started, 'stamp': now.isoformat(timespec='seconds')})
        # A browser that renews its address leaves the old one behind.
        db.execute(text('DELETE FROM push_subscriptions WHERE installation_id=:id AND endpoint NOT IN ('
                        'SELECT endpoint FROM push_subscriptions WHERE installation_id=:id '
                        'ORDER BY updated_at DESC, endpoint=:endpoint DESC LIMIT :keep)'),
                   {'id': ident, 'endpoint': endpoint, 'keep': MAX_PER_INSTALLATION})


def unsubscribe(ident: str, endpoint: str) -> None:
    with Session.begin() as db:
        values = {'endpoint': endpoint, 'id': ident}
        if db.execute(text('DELETE FROM push_subscriptions WHERE endpoint=:endpoint AND installation_id=:id'), values).rowcount:
            db.execute(text('DELETE FROM push_alerts WHERE endpoint=:endpoint'), values)


def forget(db, ident: str) -> None:
    db.execute(text('DELETE FROM push_alerts WHERE endpoint IN '
                    '(SELECT endpoint FROM push_subscriptions WHERE installation_id=:id)'), {'id': ident})
    db.execute(text('DELETE FROM push_subscriptions WHERE installation_id=:id'), {'id': ident})


def send(subscription: dict, message: dict, ttl: int) -> int:
    """Returns the push service's status; 0 when it could not be reached."""
    from pywebpush import WebPushException, webpush
    import requests
    try:
        response = webpush({'endpoint': subscription['endpoint'],
                            'keys': {'p256dh': subscription['p256dh'], 'auth': subscription['auth']}},
                           json.dumps(message), vapid_private_key=os.environ['VAPID_PRIVATE_KEY'],
                           vapid_claims={'sub': os.getenv('PUBLIC_SITE_URL', 'https://techwatch.vediho.com')},
                           ttl=ttl, timeout=10)
        return response.status_code
    except WebPushException as error:
        return error.response.status_code if error.response is not None else 0
    except requests.RequestException:
        return 0


def _settle(subscription: dict, status: int, undo: str, values: dict) -> bool:
    """Record the outcome. A failed send gives its claim back so the next pass retries."""
    key = {'endpoint': subscription['endpoint']}
    if 200 <= status < 300:
        with Session.begin() as db:
            db.execute(text('UPDATE push_subscriptions SET failures=0 WHERE endpoint=:endpoint'), key)
        return True
    with Session.begin() as db:
        if status in (404, 410) or subscription['failures'] + 1 >= MAX_FAILURES:
            db.execute(text('DELETE FROM push_alerts WHERE endpoint=:endpoint'), key)
            db.execute(text('DELETE FROM push_subscriptions WHERE endpoint=:endpoint'), key)
        else:
            db.execute(text('UPDATE push_subscriptions SET failures=failures+1 WHERE endpoint=:endpoint'), key)
            db.execute(text(undo), key | values)
    return False


def brief_message(brief: dict) -> dict:
    count, lead = brief['count'], brief['items'][0]
    return {'title': 'Your Morning Brief is ready',
            'body': f"{lead['title']}" + (f" and {count - 1} more {'story' if count == 2 else 'stories'}" if count > 1 else ''),
            'url': '/?brief=1', 'tag': 'morning-brief'}


def _send_brief(subscription: dict, items, follows, now: datetime, deliver) -> bool:
    tz = zone(subscription['timezone'])
    local = now.astimezone(tz)
    day = local.date().isoformat()
    if not subscription['brief_hour'] <= local.hour < subscription['brief_hour'] + LATE_HOURS or subscription['last_brief_day'] == day:
        return False
    with Session.begin() as db:
        # The claim is made before sending, so two workers cannot both notify.
        claimed = db.execute(text('UPDATE push_subscriptions SET last_brief_day=:day WHERE endpoint=:endpoint '
                                  'AND (last_brief_day IS NULL OR last_brief_day<>:day)'),
                             {'day': day, 'endpoint': subscription['endpoint']}).rowcount
    if not claimed:
        return False
    try:
        brief = build(subscription['installation_id'], items(), follows(subscription['installation_id']), tz, now)
        if not brief['items']:
            return False
        status = deliver(subscription, brief_message(brief), LATE_HOURS * 3600)
    except Exception as error:
        print(f'Morning Brief notification failed: {type(error).__name__}', flush=True)
        status = 0
    return _settle(subscription, status, 'UPDATE push_subscriptions SET last_brief_day=:previous WHERE endpoint=:endpoint',
                   {'previous': subscription['last_brief_day']})


def major_stories(items: list[dict], now: datetime) -> list[dict]:
    """New model launches by the labs themselves, and confirmed critical events."""
    newest = now - timedelta(hours=ALERT_FRESH_HOURS)
    chosen = []
    for item in items:
        if item['fictional'] or not (ai_launch(item) or importance(item) == 110):
            continue
        try:
            seen = datetime.fromisoformat(item['first_seen_at'])
            published = datetime.fromisoformat(str(item['published_at'])[:10]).replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        # A story found days late, such as when a source is added, is not breaking.
        if (seen if seen.tzinfo else seen.replace(tzinfo=timezone.utc)) >= newest and published >= now - timedelta(days=2):
            chosen.append(item)
    return sorted(chosen, key=lambda item: (importance(item), item['first_seen_at']), reverse=True)


def _send_alerts(subscription: dict, stories: list[dict], now: datetime, deliver) -> int:
    local = now.astimezone(zone(subscription['timezone']))
    if local.hour >= QUIET_FROM or local.hour < QUIET_UNTIL:
        return 0  # The Morning Brief covers the night.
    day, sent = local.date().isoformat(), 0
    for item in stories:
        key = {'endpoint': subscription['endpoint'], 'release': item['release_id'], 'day': day}
        with Session.begin() as db:
            if db.execute(text('SELECT count(*) FROM push_alerts WHERE endpoint=:endpoint AND day=:day'), key).scalar() >= MAX_ALERTS_A_DAY:
                break
            claimed = db.execute(text('INSERT INTO push_alerts (endpoint,release_id,day,sent_at) '
                                      'VALUES (:endpoint,:release,:day,:stamp) ON CONFLICT(endpoint,release_id) DO NOTHING'),
                                 key | {'stamp': now.isoformat(timespec='seconds')}).rowcount
        if not claimed:
            continue
        status = deliver(subscription, {'title': item['title'], 'body': item['summary'][:180],
                                        'url': f"/?story={item['id']}", 'tag': f"story-{item['release_id']}"}, 6 * 3600)
        if not _settle(subscription, status, 'DELETE FROM push_alerts WHERE endpoint=:endpoint AND release_id=:release',
                       {'release': item['release_id']}):
            break
        sent += 1
    return sent


def configured() -> bool:
    return bool(os.getenv('VAPID_PRIVATE_KEY')) and os.getenv('OFFLINE_MODE') != '1'


def run(items, follows, now: datetime | None = None, deliver=send) -> dict[str, int]:
    """One delivery pass. `items` and `follows` are callables, read only when needed."""
    now = now or _now()
    with Session() as db:
        subscriptions = [dict(row) for row in db.execute(text('SELECT * FROM push_subscriptions')).mappings()]
    if not subscriptions:
        return {'briefs': 0, 'alerts': 0}
    def wanted(row):
        hour = now.astimezone(zone(row['timezone'])).hour
        return row['launches'] or row['brief_hour'] <= hour < row['brief_hour'] + LATE_HOURS
    subscriptions = [row for row in subscriptions if wanted(row)]
    if not subscriptions:
        return {'briefs': 0, 'alerts': 0}
    cached = items()
    stories = major_stories(cached, now)
    with ThreadPoolExecutor(8) as pool:
        briefs = sum(pool.map(lambda row: _send_brief(row, lambda: cached, follows, now, deliver), subscriptions))
        alerts = sum(pool.map(lambda row: _send_alerts(row, stories, now, deliver),
                              [row for row in subscriptions if row['launches']])) if stories else 0
    return {'briefs': briefs, 'alerts': alerts}


def housekeeping(now: datetime | None = None) -> None:
    now = now or _now()
    prune(now)
    with Session.begin() as db:
        db.execute(text('DELETE FROM push_alerts WHERE sent_at<:cutoff'),
                   {'cutoff': (now - timedelta(days=30)).isoformat(timespec='seconds')})
