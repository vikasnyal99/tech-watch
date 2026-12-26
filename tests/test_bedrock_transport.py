import json
from botocore.credentials import Credentials
import backend.bedrock_transport as transport


def test_signs_bedrock_responses_with_iam_without_static_key(monkeypatch):
    class Session:
        def get_credentials(self):
            return Credentials('test-access', 'test-secret', 'test-session')
    captured = {}
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {'status': 'completed'}
    def post(url, *, content, headers, timeout):
        captured.update(url=url, body=json.loads(content), headers=headers, timeout=timeout)
        return Response()
    monkeypatch.setattr(transport.boto3, 'Session', Session)
    monkeypatch.setattr(transport.httpx, 'post', post)
    result = transport.create_response({'model': 'global.amazon.ergo-1.0', 'store': False}, timeout=25)
    assert result['status'] == 'completed'
    assert captured['url'] == 'https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1/responses'
    assert captured['body']['store'] is False
    assert captured['headers']['Authorization'].startswith('AWS4-HMAC-SHA256')
    assert captured['headers']['X-Amz-Security-Token'] == 'test-session'
    assert captured['timeout'] == 25


def test_bedrock_editorial_does_not_require_openai_key(monkeypatch):
    import backend.intelligence as intelligence
    monkeypatch.setenv('AI_ENABLED', '1')
    monkeypatch.setenv('AI_PROVIDER', 'bedrock')
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('OFFLINE_MODE', raising=False)
    calls = []
    monkeypatch.setattr(transport, 'create_response', lambda payload, timeout: calls.append((payload, timeout)) or {'status': 'completed'})
    assert intelligence.configured()
    assert intelligence.request_ai({'model': 'global.openai.gpt-6-luna'}, 25)['status'] == 'completed'
    assert calls[0][0]['model'] == 'global.openai.gpt-6-luna'
