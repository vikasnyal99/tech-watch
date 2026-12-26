"""Conservative news-worthiness for official status reports, not measured reach."""
import re
from datetime import datetime, timezone

SMALL = re.compile(r'\b(?:small (?:number|subset|percentage)|limited number|individual (?:user|customer)|single (?:customer|user)|some (?:users|customers)|subset of (?:users|customers|stacks))\b', re.I)
DISRUPTION = re.compile(r'\b(?:availability issues|service disruption|outage|unavailable|unable|cannot|can.t|fail\w*|error\w*|disrupt\w*|inaccessible|down|unable to|prevent\w*|elevated (?:error|failure))\b', re.I)
GLOBAL = re.compile(r'\b(?:worldwide|globally|global outage|all regions|across (?:all|multiple) regions)\b', re.I)
REGIONAL = re.compile(r'\b(?:europe|european|EU|north america|south america|asia|africa|india|australia|united states|multiple regions)\b', re.I)


def _stamp(value):
    try:
        result = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def assess_incident(incident, stamp=None):
    """Return (score, severity, reason). Major labels alone never establish scope."""
    text = (incident.get('title') or '') + ' ' + (incident.get('summary') or '')
    impact = str(incident.get('impact') or '').casefold()
    sentences = [incident.get('title') or '', *re.split(r'(?<=[.!?])\s+', incident.get('summary') or '')]
    global_outage = any(GLOBAL.search(part) and DISRUPTION.search(part) and not re.search(r'\bunaffected\b', part, re.I) for part in sentences)
    if impact not in ('major', 'critical') and not (impact == 'unknown' and global_outage):
        return 0, 'unknown', 'provider has not established major or global impact'
    if SMALL.search(text):
        return 0, 'unknown', 'provider describes limited customer scope'
    if not DISRUPTION.search(text):
        return 0, 'unknown', 'no clearly described service disruption'
    start = _stamp(incident.get('started_at'))
    resolved = _stamp(incident.get('resolved_at'))
    if str(incident.get('status') or '').casefold() in ('resolved', 'postmortem') and not resolved:
        return 0, 'unknown', 'resolution time not established'
    end = resolved or stamp or datetime.now(timezone.utc)
    if not start or (end - start).total_seconds() < 30 * 60:
        return 0, 'unknown', 'duration not yet established or under 30 minutes'
    if global_outage:
        return 90, 'high', 'provider reports sustained global or multi-region disruption'
    if any((REGIONAL.search(part) or re.search(r'\bU\.?S\.?\b', part)) and DISRUPTION.search(part) and not re.search(r'\bunaffected\b', part, re.I) for part in sentences):
        return 75, 'medium', 'provider reports sustained broad regional disruption'
    return 0, 'unknown', 'broad geographic scope not established'
