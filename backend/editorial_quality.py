"""Read-only editorial coverage audit for published news.

A length pass does not establish readability or factual support. This module is a
shadow check: it never changes a brief, its publication state, or its source.
"""
import json

from sqlalchemy import text

from backend.briefing_copy import MIN_SUMMARY_WORDS, summary_word_count
from backend.db import Session


def audit_rows(rows, minimum=MIN_SUMMARY_WORDS):
    """Summarize a single snapshot without exposing story text or source data."""
    by_source = {}
    under = 0
    for row in rows:
        source = row.get('source_id') or 'unknown'
        group = by_source.setdefault(source, {'published': 0, 'below_minimum': 0,
                                              'stored_source_at_least_minimum': 0,
                                              'missing_stored_source': 0})
        group['published'] += 1
        summary = row.get('summary') or ''
        source_text = row.get('description') or ''
        if summary_word_count(summary) < minimum:
            under += 1
            group['below_minimum'] += 1
            if not source_text.strip():
                group['missing_stored_source'] += 1
            elif summary_word_count(source_text) >= minimum:
                # Length alone cannot prove that the stored text is useful or safe.
                group['stored_source_at_least_minimum'] += 1
    return {'minimum_words': minimum, 'published': sum(g['published'] for g in by_source.values()),
            'below_minimum': under, 'by_source': dict(sorted(by_source.items()))}


def audit_published():
    # The correlated subquery avoids inflating counts if a revision has multiple facts.
    with Session() as db:
        rows = db.execute(text("SELECT b.summary,r.source_id,"
                               "(SELECT f.description FROM release_facts f WHERE f.revision_id=b.revision_id "
                               "ORDER BY f.id LIMIT 1) AS description "
                               "FROM tech_briefs b JOIN technology_releases r ON r.id=b.release_id "
                               "WHERE b.status='published' AND b.fictional=0")).mappings().all()
    return audit_rows(rows)


if __name__ == '__main__':
    print(json.dumps(audit_published(), indent=2))
