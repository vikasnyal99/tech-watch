import json

import pytest

from backend.rss_source import parse_feed
from backend.special_sources import parse_apache_security, parse_github_advisories


def test_apache_advisories_are_individual_and_never_use_private_report_date():
    html = '''<dl><dt><h3 id="CVE-2026-12345">CVE-2026-12345 (critical):
      <name>HTTP/2 vulnerability</name></h3></dt><dd><p>Source details.</p><table>
      <tr><td class="cve-header">Reported to security team</td><td class="cve-value">2026-01-01</td></tr>
      <tr><td class="cve-header">Update 2.4.71 released</td><td class="cve-value">2026-11-11</td></tr>
      </table></dd><dt><h3 id="CVE-2026-12346"><name>Other vulnerability</name></h3></dt>
      <dd><table><tr><td class="cve-header">Reported to security team</td>
      <td class="cve-value">2026-02-01</td></tr></table></dd></dl>'''
    items = parse_apache_security(html)
    assert len(items) == 2
    assert items[0].published_at == '2026-11-11'
    assert items[0].url.endswith('#CVE-2026-12345')
    assert items[1].published_at is None
    with pytest.raises(ValueError):
        parse_apache_security('<html>changed structure</html>')


def test_project_advisories_use_project_technology_and_parsed_patched_version():
    advisory = {'ghsa_id': 'GHSA-aaaa-bbbb-cccc', 'html_url': 'https://github.com/containerd/containerd/security/advisories/GHSA-aaaa-bbbb-cccc', 'summary': 'Container runtime issue', 'description': 'Description', 'severity': 'high', 'published_at': '2026-11-19T00:00:00Z', 'vulnerabilities': [{'package': {'ecosystem': 'go', 'name': 'containerd'}, 'first_patched_version': {'identifier': '2.1.0'}}]}
    entry = parse_github_advisories(json.dumps([advisory]), technology_override='containerd')[0]
    assert entry.technology == 'containerd'
    assert 'First patched version: 2.1.0.' in entry.excerpt
    assert entry.kind == 'security'


def test_openssl_security_release_identified_from_description():
    feed = '''<rss version="2.0"><channel><title>Releases</title><link>https://github.com/openssl/openssl</link><description>Releases</description><item><title>OpenSSL 4.0.3</title><link>https://github.com/openssl/openssl/releases/tag/openssl-4.0.3</link><description>Security patch release addressing CVE-2026-12345.</description></item></channel></rss>'''
    entry = parse_feed(feed, 'https://github.com/openssl/openssl/releases.atom', force_release=True, security_from_excerpt=True)[0]
    assert entry.kind == 'security'
