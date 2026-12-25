"""CP24 integration tests at actual repository paths; R50 suites not rerun."""
import builtins
import copy
import hashlib
import io
import json
import os
import sys
import unittest
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import news05_publication_status as status
import news05_transfer as wire
import publication_release_checks as validator
import news_delivery_monitor as monitor
import public_release_observation as public
import telegram_release as telegram
import prior_fixture as old

BASE = Path(os.environ['NEWS05_REVIEW_ROOT']).resolve()
FIX = Path(__file__).resolve().parents[1] / 'fixtures'
CONFIG = json.loads((BASE/'assets/appstore/config.json').read_text(encoding='utf-8'))
IDS = {a['slug']:a['id'] for a in CONFIG['apps']}
PROJECTION = json.loads((FIX/'web_projection.json').read_text())

def fixture():
    f = old.fixture()
    # Use the exact pinned config's identity projection (not a second registry).
    f['config'] = {'apps':[{'slug':a['slug'],'id':a['id']} for a in CONFIG['apps']]}
    return f

def export(scope='public-preview', slug=old.SLUG, f=None):
    return wire.transfer(scope=scope, slug=slug, **(fixture() if f is None else f))

class CP24Integration(unittest.TestCase):
    def test_01_exact_import_paths(self):
        for m in (wire,status,validator,monitor,public,telegram):
            self.assertEqual(Path(m.__file__).resolve(), BASE/'tools'/(m.__name__+'.py'))
        self.assertIs(status.evaluate, validator.evaluate)
        self.assertIs(status.inspect_delivery, monitor.inspect_delivery)
        self.assertIs(status.require_current, public.require_current)
        self.assertIs(status.APPS, telegram.APPS)
    def test_02_actual_config_parity(self):
        self.assertEqual(IDS, PROJECTION['apps'])
        self.assertEqual(IDS, {k:v[0] for k,v in telegram.APPS.items()})
        self.assertEqual(len(CONFIG['apps']),4)
        self.assertEqual(len(set(IDS.values())),4)
        self.assertEqual(len(CONFIG['storefronts']),6)
        self.assertEqual(len(CONFIG['proposedStorefronts']),8)
        self.assertEqual(CONFIG['activationApprovals'],{})
    def test_03_public_fixture_byte_parity(self):
        self.assertEqual(export(),(FIX/'public-preview.json').read_bytes())
    def test_04_operator_fixture_byte_parity(self):
        self.assertEqual(export('operator-preview'),(FIX/'operator-preview.json').read_bytes())
    def test_05_exact_one_app_per_scope(self):
        for slug, app_id in IDS.items():
            for scope in ('public-preview','operator-preview'):
                with self.subTest(slug=slug,scope=scope):
                    raw=export(scope,slug); d=json.loads(raw); r=d['row']
                    self.assertEqual(r['app'],{'slug':slug,'appStoreId':app_id})
                    self.assertEqual(set(d),{'schema','scope','environment','status','authorization','reviewOnly','observedAt','validUntil','row'})
                    self.assertEqual((d['schema'],d['scope'],d['environment'],d['status'],d['authorization'],d['reviewOnly']),('ibajuraj.news05.review/1',scope,'synthetic','HOLD',False,True))
                    self.assertLessEqual(len(raw),16*1024)
                    self.assertEqual(raw,json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii'))
                    self.assertEqual(set(r),{'app','publicRelease','webDeployment'} if scope=='public-preview' else {'app','publicationValidator','newsDelivery','deliveryConfirmed','webDeployment','privacyAcceptance'})
    def test_06_delegates_real_dependencies(self):
        with patch.object(status,'evaluate',wraps=validator.evaluate) as v, patch.object(status,'inspect_delivery',wraps=monitor.inspect_delivery) as m, patch.object(status,'require_current',wraps=public.require_current) as o:
            r=json.loads(export('operator-preview'))['row']
            self.assertEqual(v.call_count,1);self.assertEqual(m.call_count,1);self.assertEqual(o.call_count,4)
            self.assertEqual(r['publicationValidator']['automaticStatus'],'PASS')
            self.assertEqual(r['publicationValidator']['status'],'HOLD')
            self.assertEqual(r['newsDelivery']['status'],'PENDING')
            self.assertFalse(r['deliveryConfirmed'])
    def test_07_no_runtime_io_or_mutation(self):
        f=fixture(); before=copy.deepcopy(f)
        def denied(*args,**kwargs): raise AssertionError('forbidden I/O or publishing action')
        with ExitStack() as stack:
            for target in ('socket.socket','socket.create_connection','urllib.request.urlopen','subprocess.Popen','subprocess.run','os.system','os.open','builtins.open','io.open','pathlib.Path.write_bytes','pathlib.Path.write_text','telegram_release.api','telegram_release.credentials','telegram_release.send','telegram_release.persist','telegram_release.deliver','telegram_release.git'):
                stack.enter_context(patch(target,side_effect=denied))
            export('public-preview',f=f); export('operator-preview',f=f)
        self.assertEqual(f,before)
    def test_08_private_sentinel_redaction(self):
        f=fixture(); p=f['candidates'][old.SLUG]['profile']; s=f['candidates'][old.SLUG]['snapshot']
        marker='CP24-SYNTHETIC-NO-LEAK-7777'
        s['groups']['productPage']['data'][0]['description']=marker
        s['groups']['productPage']['data'][0]['supportUrl']='https://example.test/'+marker
        f['catalog']['apps'][old.SLUG]['verifiedLocalizations']['sk'][old.FIXTURE_VERSION]['notes']=marker
        for scope in ('public-preview','operator-preview'):
            raw=export(scope,f=f); d=json.loads(raw)
            for word in (marker,'example.test','SYNTHETIC-NOT-PUBLIC-TEXT','supportUrl','description','bundleId','receiptId','token','placementId','imageId'):
                self.assertNotIn(word,raw.decode('ascii'))
            if scope=='public-preview':
                for word in ('4242','99.0.2','publicationValidator','newsDelivery','syntheticReportSha256'):
                    self.assertNotIn(word,raw.decode('ascii'))
            else: self.assertEqual(d['row']['publicationValidator']['status'],'HOLD')
    def test_09_one_hour_component_boundary(self):
        f=fixture(); f['now']=old.NOW+timedelta(seconds=3600)
        d=json.loads(export(f=f));r=d['row']['publicRelease']
        self.assertEqual(r['status'],'PASS'); self.assertEqual(r['validUntil'],'2026-12-04T09:00:00Z')
        self.assertEqual(d['validUntil'],'2026-12-04T10:00:00Z')
        f['now']+=timedelta(seconds=1)
        self.assertNotEqual(json.loads(export(f=f))['row']['publicRelease']['status'],'PASS')
        cand=json.loads(export('operator-preview',f=f))['row']['publicationValidator']
        self.assertTrue(all(c['status']=='STALE' for c in cand['checks'].values()))
    def test_10_run_attempt_drift(self):
        f=fixture();f['run_attempt']='2'
        self.assertEqual(json.loads(export(f=f))['row']['publicRelease']['status'],'HOLD')
        r=json.loads(export('operator-preview',f=f))['row'];self.assertEqual(r['newsDelivery']['status'],'HOLD');self.assertFalse(r['deliveryConfirmed'])
    def test_11_inventory_scope_fail_closed(self):
        for s in ('lex-drive','general','TradeBook','Web_a_Telegram','unknown'):
            with self.assertRaises(ValueError):export(slug=s)
        for s in ('both','operator','public','production'):
            with self.assertRaises(ValueError):export(scope=s)
        for e in ('production','staging','unknown'):
            f=fixture();f['environment']=e
            with self.assertRaises(ValueError):export(f=f)
        f=fixture(); f['config']['apps'][0]=f['config']['apps'][1].copy()
        with self.assertRaises(ValueError):export(f=f)
    def test_12_uncertain_receipt_is_not_delivery(self):
        f=fixture(); f['ledger']['apps'][old.SLUG]['pending']={'version':old.FIXTURE_VERSION,'date':'2026-12-04T06:00:00Z'}
        r=json.loads(export('operator-preview',f=f))['row'];self.assertEqual(r['newsDelivery']['status'],'UNCERTAIN');self.assertFalse(r['deliveryConfirmed'])
        self.assertEqual(json.loads(export(f=f))['row']['publicRelease']['status'],'PASS')

if __name__=='__main__':unittest.main(verbosity=2)
