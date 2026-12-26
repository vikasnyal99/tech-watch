from backend.editorial_quality import audit_rows


def test_quality_audit_counts_source_coverage_without_mutating_rows():
    rows = [
        {'source_id': 'one', 'summary': 'Very brief.', 'description': ' '.join(['fact'] * 40)},
        {'source_id': 'one', 'summary': ' '.join(['word'] * 35), 'description': ''},
        {'source_id': 'two', 'summary': 'Short.', 'description': None},
    ]
    result = audit_rows(rows)
    assert result['published'] == 3
    assert result['below_minimum'] == 2
    assert result['by_source']['one'] == {'published': 2, 'below_minimum': 1,
                                         'stored_source_at_least_minimum': 1,
                                         'missing_stored_source': 0}
    assert result['by_source']['two']['missing_stored_source'] == 1
    assert rows[0]['summary'] == 'Very brief.'


def test_source_length_is_not_claimed_as_editorial_quality():
    result = audit_rows([{'source_id': 'one', 'summary': 'Brief.',
                          'description': ' '.join(['marketing'] * 40)}])
    assert result['below_minimum'] == 1
    assert result['by_source']['one']['stored_source_at_least_minimum'] == 1
    assert 'ready_to_publish' not in result['by_source']['one']


def test_ai_error_category_records_status_without_exposing_provider_response():
    import httpx
    from backend.engine import ai_error_category
    request = httpx.Request('POST', 'https://example.invalid/')
    response = httpx.Response(401, request=request, text='sensitive provider details')
    error = httpx.HTTPStatusError('sensitive provider details', request=request, response=response)
    assert ai_error_category(error) == 'HTTPStatusError:401'
