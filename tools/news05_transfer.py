"""NEWS-05 local handoff wire candidate, one app and one scope per message.

Uses the existing projection and its real validator/monitor dependencies. Only
trusted synthetic lab inputs are accepted. Not a provider, signer, credential
checker, production exporter or publishing authorization. No network or I/O.
"""
import json
from datetime import datetime, timedelta, timezone
from news05_publication_status import project_review

SCHEMA = 'ibajuraj.news05.review/1'
MAX_BYTES = 16 * 1024
SCOPES = {'public-preview': 'publicPreview', 'operator-preview': 'operatorPreview'}


def utc_seconds(now):
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None or now.microsecond != 0:
        raise ValueError('invalid review clock')
    return now.astimezone(timezone.utc).replace(microsecond=0).strftime('%Y-%m-%dT%H:%M:%SZ')


def transfer(*, scope, slug, **fixture):
    """Produce one bounded canonical ASCII JSON document or fail closed.

    No combined public/operator export. All documents retain synthetic/HOLD.
    Caller cannot supply a preconstructed projection or arbitrary output data.
    """
    if scope not in SCOPES or not isinstance(slug, str) or fixture.get('environment') != 'synthetic':
        raise ValueError('review scope not available')
    now = fixture['now']
    out = project_review(**fixture)
    if (out.get('reason') != 'review-only' or out.get('status') != 'HOLD' or
            out.get('reviewOnly') is not True or out.get('environment') != 'synthetic' or
            any(out.get(k) is not False for k in ('authorization','releaseAllowed','sendAllowed','resendAllowed','clearPendingAllowed'))):
        raise ValueError('projection held')
    matches = [r for r in out[SCOPES[scope]] if r['app']['slug'] == slug]
    if len(matches) != 1:
        raise ValueError('identity not available')
    row = matches[0]
    expected = ({'app','publicRelease','webDeployment'} if scope == 'public-preview' else
                {'app','publicationValidator','newsDelivery','deliveryConfirmed','webDeployment','privacyAcceptance'})
    if set(row) != expected or (scope == 'operator-preview' and row['deliveryConfirmed'] is not False):
        raise ValueError('projection boundary mismatch')
    # The proposed local wire is deliberately second-resolution UTC, without
    # silently rounding upstream evidence or extending its freshness window.
    def require_canonical_times(value):
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ('date','observedAt','validUntil'):
                    if not isinstance(v,str) or len(v) != 20 or not v.endswith('Z'):
                        raise ValueError('unsupported timestamp precision')
                    parsed = datetime.fromisoformat(v[:-1] + '+00:00')
                    if utc_seconds(parsed) != v:
                        raise ValueError('noncanonical timestamp')
                else:
                    require_canonical_times(v)
    require_canonical_times(row)
    payload = {'schema': SCHEMA,'scope':scope,'environment':'synthetic','status':'HOLD',
               'authorization':False,'reviewOnly':True,'observedAt':utc_seconds(now),
               'validUntil':utc_seconds(now + timedelta(hours=1)),'row':row}
    data = json.dumps(payload,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
    if len(data) > MAX_BYTES:
        raise ValueError('review document too large')
    return data
