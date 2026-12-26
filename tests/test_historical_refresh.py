import pytest

from backend import historical_refresh as refresh
from backend.ai_budget import BudgetUnavailable


def test_identifies_short_and_truncated_existing_cards():
    good_summary = ' '.join(['word'] * 35)
    assert refresh.needs_refresh('A short title', 'Too brief')
    assert refresh.needs_refresh('An incomplete title…', good_summary)
    assert refresh.needs_refresh('One two three four five six seven eight nine ten', good_summary)
    assert not refresh.needs_refresh('A complete title', good_summary)


def test_refresh_does_not_publish_unverified_draft(monkeypatch):
    row = {'description': 'Source sentence with supported facts. ' * 12,
           'raw_text': 'Official title\narticle', 'source_url': 'https://example.com',
           'revision_id': 'rev', 'source_id': 'test'}
    draft = {'confidence': 'high', 'severity': 'low', 'title': 'A complete title',
             'summary': ' '.join(['word'] * 35), 'why_it_matters': 'A specific consequence.',
             'next_action': 'Check the affected version.'}
    monkeypatch.setenv('EDITORIAL_ENFORCE_MIN_WORDS', '1')
    monkeypatch.setattr(refresh, 'reserve', lambda *a, **k: 'reservation')
    monkeypatch.setattr(refresh, 'settle', lambda *a, **k: None)
    monkeypatch.setattr(refresh, 'analyze', lambda *a, **k: dict(draft))
    monkeypatch.setattr(refresh, 'verify', lambda *a, **k: {'supported': False})
    assert refresh.refresh(row) == 'verification_failed'


def test_refresh_stops_on_budget_and_preserves_sparse_source(monkeypatch):
    row = {'description': 'too short', 'raw_text': 'Official title', 'source_url': 'https://example.com'}
    assert refresh.refresh(row) == 'insufficient_source'
    row.update(description='Sufficient source facts. ' * 15, revision_id='rev')
    def budget(*args, **kwargs):
        raise BudgetUnavailable('tomorrow', 'daily AI call limit reached')
    monkeypatch.setattr(refresh, 'reserve', budget)
    with pytest.raises(BudgetUnavailable):
        refresh.refresh(row)
