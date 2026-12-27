"""Run separately from HTTP; PROCESS_ONCE=1 provides a deterministic smoke command."""
import json
import os
import time
import threading
import re
from hashlib import sha256
from sqlalchemy import text
from backend import community, push
from backend.db import Session
from backend.service_health import recent_statuspage_incidents
from backend.incident_ranking import assess_incident
from backend.editorial_quality import audit_published
from backend.db import migrate
from backend.engine import (run_once, schedule_due, schedule_ai_backfill, schedule_verify_existing,
                            publish_existing_routine_ai, publish_existing_verified_ai,
                            seed_source, seed_rss_sources, seed_lead_sources, sync_service_incidents,
                            expire_pipeline_drafts, prune_fetch_history, published_items, recover_recent_rust_release_announcements, recover_recent_ai_developer_updates)


def sync_recent_significant_outages():
    history = recent_statuspage_incidents()
    with Session() as db:
        existing = {(row[0], row[1]) for row in db.execute(text("SELECT r.source_id,r.version FROM technology_releases r JOIN tech_briefs b ON b.release_id=r.id WHERE r.source_id LIKE 'status:%' AND b.status='published'"))}
    incidents = []
    for item in history:
        source_id = 'status:' + re.sub(r'[^a-z0-9]+', '-', item['provider'].casefold()).strip('-')
        version = 'incident-' + sha256(item['id'].encode()).hexdigest()[:24]
        if assess_incident(item)[0] >= 70 or (source_id, version) in existing:
            incidents.append(item)
    if incidents:
        snapshot = {'offline': False, 'providers': [{'name': name, 'available': True} for name in {item['provider'] for item in incidents}], 'incidents': incidents}
        sync_service_incidents(snapshot, cleanup=False)


def safe_sync_history():
    try:
        sync_recent_significant_outages()
    except Exception as error:
        print(f'Status history synchronization failed: {type(error).__name__}', flush=True)


def safe_community_refresh():
    try:
        print(f'Community signals: {community.refresh()}', flush=True)
    except Exception as error:
        print(f'Community signals failed: {type(error).__name__}', flush=True)


def followed_technologies(ident: str) -> set[str]:
    with Session() as db:
        row = db.execute(text('SELECT data FROM preferences WHERE installation_id=:id'), {'id': ident}).first()
    return set(json.loads(row[0]).get('follows') or []) if row else set()


def deliver_push():
    try:
        if push.configured():
            sent = push.run(lambda: community.with_points(published_items()), followed_technologies)
            if any(sent.values()):
                print(f'Notifications sent: {sent}', flush=True)
    except Exception as error:
        print(f'Notification delivery failed: {type(error).__name__}', flush=True)


def main():
    migrate()
    seed_source()
    seed_rss_sources()
    seed_lead_sources()
    if os.getenv('OFFLINE_MODE') != '1':
        recover_recent_rust_release_announcements()
        recover_recent_ai_developer_updates()
    once = os.getenv('PROCESS_ONCE') == '1'
    next_incident_check = 0.0
    next_ai_backfill = 0.0
    next_history_check = 0.0
    next_editorial_check = 0.0
    next_prune = 0.0
    next_push = 0.0
    next_housekeeping = 0.0
    push_thread = None
    next_community_check = 0.0
    community_thread = None
    history_thread = None
    while True:
        if os.getenv('OFFLINE_MODE') != '1':
            schedule_due()
            if time.monotonic() >= next_editorial_check:
                try:
                    quality = audit_published()
                    print(f"Editorial quality shadow: {quality['below_minimum']} of "
                          f"{quality['published']} published descriptions below "
                          f"{quality['minimum_words']} words", flush=True)
                except Exception as error:
                    print(f'Editorial quality shadow failed: {type(error).__name__}', flush=True)
                next_editorial_check = time.monotonic() + 21600
            if time.monotonic() >= next_push and not (push_thread and push_thread.is_alive()):
                # Delivery waits on browser push services, so it must not hold up news processing.
                push_thread = threading.Thread(target=deliver_push, daemon=True)
                push_thread.start()
                next_push = time.monotonic() + 60
            if time.monotonic() >= next_prune:
                try:
                    more = prune_fetch_history() >= 500
                except Exception as error:
                    more = False
                    print(f'Fetch history cleanup failed: {type(error).__name__}', flush=True)
                next_prune = time.monotonic() + (30 if more else 3600)
            if time.monotonic() >= next_housekeeping:
                try:
                    push.housekeeping()
                except Exception as error:
                    print(f'Notification housekeeping failed: {type(error).__name__}', flush=True)
                next_housekeeping = time.monotonic() + 21600
            if time.monotonic() >= next_incident_check:
                try:
                    sync_service_incidents()
                except Exception as error:
                    print(f'Incident synchronization failed: {type(error).__name__}: {error}', flush=True)
                next_incident_check = time.monotonic() + 300
            if time.monotonic() >= next_history_check and (history_thread is None or not history_thread.is_alive()):
                history_thread = threading.Thread(target=safe_sync_history, daemon=True)
                history_thread.start()
                next_history_check = time.monotonic() + 900
            if time.monotonic() >= next_community_check and (community_thread is None or not community_thread.is_alive()):
                community_thread = threading.Thread(target=safe_community_refresh, daemon=True)
                community_thread.start()
                next_community_check = time.monotonic() + 1800
            if time.monotonic() >= next_ai_backfill:
                publish_existing_routine_ai()
                publish_existing_verified_ai()
                schedule_verify_existing()
                schedule_ai_backfill()
                expire_pipeline_drafts()
                next_ai_backfill = time.monotonic() + 300
        processed = run_once()
        if once:
            return
        if not processed:
            time.sleep(2)


if __name__ == '__main__':
    main()
