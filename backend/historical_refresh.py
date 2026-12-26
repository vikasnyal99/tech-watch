"""One-pass, source-verified refresh of already published news cards.

Existing copy is replaced only after a separate AI check. Every provider call is
recorded in the normal budget ledger; incomplete attempts leave the card alone.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from uuid import uuid4

from sqlalchemy import text

from backend.ai_budget import BudgetUnavailable, MAX_SOURCE_CHARS, key_rejected, reserve, settle
from backend.briefing_copy import MAX_TITLE_WORDS, MIN_SUMMARY_WORDS, summary_word_count, validate_briefing_copy
from backend.db import Session
from backend.intelligence import AnalysisError, analyze, configured, verify
from backend.publication_policy import verified_auto_publishable

DRAFT_VERSION = 'historical-card-v1'
REPAIR_VERSION = 'historical-card-v1-repair'
VERIFY_VERSION = 'historical-card-v1-verify'


def needs_refresh(title, summary):
    title = (title or '').strip()
    return (len(title) > 55 or len(title.split()) > MAX_TITLE_WORDS
            or title.endswith(('…', '...'))
            or summary_word_count(summary or '') < MIN_SUMMARY_WORDS)


def candidates():
    with Session() as db:
        rows = db.execute(text("SELECT b.id,b.revision_id,b.title,b.summary,b.updated_at,b.source_url,"
            "b.source_label,r.source_id,r.published_at,v.raw_text,f.description "
            "FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id "
            "JOIN release_revisions v ON v.id=b.revision_id JOIN release_facts f ON f.revision_id=b.revision_id "
            "WHERE b.status='published' AND b.fictional=0 AND v.content_hash=r.latest_hash "
            "AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=b.id "
            "AND a.action NOT IN ('auto_publish','auto_publish_verified')) "
            "AND NOT EXISTS (SELECT 1 FROM ai_requests a WHERE a.revision_id=b.revision_id "
            "AND a.prompt_version=:version) ORDER BY r.published_at DESC,b.score DESC"),
            {'version': DRAFT_VERSION}).mappings().all()
    return [dict(row) for row in rows if needs_refresh(row['title'], row['summary'])]


def call_recorded(row, version, call):
    request = reserve(row['revision_id'], prompt_version=version)
    if request is None:
        return None
    try:
        result = call()
        if not result:
            raise AnalysisError('AI is not configured')
        usage = result.pop('_usage', {})
        settle(request, input_tokens=usage.get('input_tokens'), output_tokens=usage.get('output_tokens'))
        return result
    except Exception as exc:
        usage = exc.usage if isinstance(exc, AnalysisError) else {}
        settle(request, input_tokens=usage.get('input_tokens'), output_tokens=usage.get('output_tokens'),
               error=type(exc).__name__ + ': ' + (str(exc)[:120] if isinstance(exc, AnalysisError) else 'request failed'),
               rejected=key_rejected(exc))
        raise


def refresh(row):
    source = (row['description'] or '')[:MAX_SOURCE_CHARS]
    if len(source.strip()) < 200:
        return 'insufficient_source'
    source_title = (row['raw_text'] or '').split('\n', 1)[0].strip()
    if not source_title or not row['source_url']:
        return 'insufficient_source'
    try:
        try:
            draft = call_recorded(row, DRAFT_VERSION,
                                  lambda: analyze(source_title, source, row['source_url']))
        except AnalysisError as error:
            draft = call_recorded(row, REPAIR_VERSION,
                                  lambda: analyze(source_title, source, row['source_url'], repair_reason=str(error)))
        if not draft or draft.get('confidence') != 'high' or validate_briefing_copy(draft):
            return 'draft_not_valid'
        verdict = call_recorded(row, VERIFY_VERSION,
                                lambda: verify(source_title, source, row['source_url'], draft))
        if not verdict or not verified_auto_publishable(draft, verdict, source_text=source):
            return 'verification_failed'
        draft['verification'] = verdict
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        with Session.begin() as db:
            updated = db.execute(text("UPDATE tech_briefs SET title=:title,summary=:summary,why_it_matters=:why,"
                "next_action=:action,intelligence_json=:analysis,source_label=:label,updated_at=:stamp "
                "WHERE id=:id AND revision_id=:revision AND status='published' AND updated_at=:old_stamp "
                "AND NOT EXISTS (SELECT 1 FROM review_audit a WHERE a.brief_id=:id "
                "AND a.action NOT IN ('auto_publish','auto_publish_verified')) "
                "AND EXISTS (SELECT 1 FROM technology_releases r JOIN release_revisions v ON v.release_id=r.id "
                "WHERE v.id=:revision AND r.latest_hash=v.content_hash)"),
                {'title': draft['title'], 'summary': draft['summary'], 'why': draft['why_it_matters'],
                 'action': draft['next_action'], 'analysis': json.dumps(draft),
                 'label': row['source_label'].removeprefix('Source only · '), 'stamp': stamp,
                 'id': row['id'], 'revision': row['revision_id'], 'old_stamp': row['updated_at']})
            if updated.rowcount:
                db.execute(text('INSERT INTO review_audit (id,brief_id,action,actor,created_at) '
                                'VALUES (:id,:brief,:action,:actor,:stamp)'),
                           {'id': uuid4().hex, 'brief': row['id'], 'action': 'auto_publish_verified',
                            'actor': 'historical-refresh-v1', 'stamp': stamp})
        return 'updated' if updated.rowcount else 'changed_during_refresh'
    except BudgetUnavailable:
        raise
    except Exception as exc:
        print('error', row['source_id'], type(exc).__name__, flush=True)
        return 'provider_or_validation_error'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=30,
                        help='maximum source-backed cards to attempt in this run')
    args = parser.parse_args()
    if not configured():
        raise SystemExit('AI is not configured')
    rows = candidates()
    print('candidates', len(rows), flush=True)
    counts = Counter()
    attempted = 0
    for row in rows:
        if attempted >= args.limit:
            break
        try:
            outcome = refresh(row)
        except BudgetUnavailable as exc:
            print('budget_stop', str(exc), 'retry_at', exc.retry_at, flush=True)
            break
        counts[outcome] += 1
        if outcome != 'insufficient_source':
            attempted += 1
        print('result', row['source_id'], outcome, flush=True)
    print('totals', json.dumps(counts, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
