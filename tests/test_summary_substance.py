from backend.briefing_copy import summary_word_count, validate_briefing_copy
from backend.engine import source_summary


def test_long_package_name_does_not_make_a_short_summary_substantive(monkeypatch):
    monkeypatch.setenv('EDITORIAL_ENFORCE_MIN_WORDS', '1')
    copy = {
        'title': 'Windows runtime security update',
        'summary': ('A vulnerability affects Microsoft.NETCore.App.Runtime.win-arm64. '
                    'The advisory lists affected versions and identifies an available fix for the package.'),
        'why_it_matters': 'Applications using affected runtime packages should review the advisory.',
        'next_action': 'Check affected versions and update the runtime.',
    }
    assert len(copy['summary']) >= 130
    assert 'summary needs at least 35 source-backed words' in validate_briefing_copy(copy)


def test_source_summary_includes_complete_sentences_until_word_target(monkeypatch):
    monkeypatch.setenv('EDITORIAL_ENFORCE_MIN_WORDS', '1')
    source = ('The project released an update for its runtime. '
              'The update addresses a problem affecting applications using a particular configuration. '
              'The maintainers recommend checking the published release notes before upgrading. '
              'The source also lists the versions that received the fix and the configurations affected.')
    summary = source_summary(source, max_chars=510)
    assert summary_word_count(summary) >= 35
    assert summary == source


def test_headline_must_be_complete_and_compact_when_quality_gate_enabled(monkeypatch):
    monkeypatch.setenv('EDITORIAL_ENFORCE_MIN_WORDS', '1')
    copy = {
        'title': 'A long title that trails off in the news card…',
        'summary': ' '.join(['detail'] * 35),
        'why_it_matters': 'The source explains the change for developers.',
        'next_action': 'Check the official release notes for the change.',
    }
    errors = validate_briefing_copy(copy)
    assert 'title must be complete' in errors
    assert 'title exceeds 9 words' in errors
