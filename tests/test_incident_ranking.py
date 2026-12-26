from datetime import datetime, timedelta, timezone

from backend.incident_ranking import assess_incident


def incident(**changes):
    now = datetime.now(timezone.utc)
    value = {'title': 'Stack Creation Failing for Grafana Cloud Users in Europe',
             'summary': 'A critical incident caused stack creation to fail for users located in the EU, while US users were unaffected.',
             'impact': 'major', 'started_at': (now - timedelta(hours=2)).isoformat(),
             'resolved_at': now.isoformat()}
    value.update(changes)
    return value


def test_regional_incident_is_not_global_or_breaking():
    assert assess_incident(incident())[:2] == (75, 'medium')
    assert assess_incident(incident(title='Worldwide API outage', summary='All users globally cannot use the API.'))[:2] == (90, 'high')


def test_short_small_or_unknown_incidents_do_not_enter_news():
    now = datetime.now(timezone.utc)
    assert assess_incident(incident(started_at=(now - timedelta(minutes=5)).isoformat()))[0] == 0
    assert assess_incident(incident(summary='A small number of users in Europe cannot create stacks.'))[0] == 0
    assert assess_incident(incident(impact='minor'))[0] == 0
    assert assess_incident(incident(title='Service issues', summary='The service is unavailable.', started_at=None))[0] == 0
    assert assess_incident(incident(title='Service issues', summary='The service is unavailable.'))[0] == 0


def test_unknown_provider_severity_requires_explicit_global_scope():
    globally = incident(title='Worldwide API outage', summary='The service is unavailable worldwide.', impact='unknown')
    assert assess_incident(globally)[:2] == (90, 'high')
    assert assess_incident(incident(impact='unknown'))[0] == 0
