"""IAM-authenticated Amazon Bedrock Responses API transport.

This module performs no requests until explicitly called. Configuration and
billing must be verified before routing production traffic to it.
"""
import json
import os

import boto3
import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest


def create_response(payload: dict, *, region: str | None = None, timeout: float = 90.0) -> dict:
    region = region or os.getenv('BEDROCK_REGION', 'us-east-1')
    credentials = boto3.Session().get_credentials()
    if credentials is None:
        raise RuntimeError('AWS credentials unavailable for Bedrock')
    url = f'https://bedrock-runtime.{region}.amazonaws.com/openai/v1/responses'
    body = json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    request = AWSRequest(method='POST', url=url, data=body,
                         headers={'Content-Type': 'application/json'})
    SigV4Auth(credentials.get_frozen_credentials(), 'bedrock', region).add_auth(request)
    response = httpx.post(url, content=body, headers=dict(request.headers.items()), timeout=timeout)
    response.raise_for_status()
    return response.json()
