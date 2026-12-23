"""Fixture-only contract and pipeline checks; creates ephemeral test public keys."""
import base64,copy,hashlib,json,os,shutil,sys,tempfile,unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from phase17_acceptance import run,Refused,load
from create_fixture import generate
ROOT=Path(os.environ['MNQ_DASHBOARD_ROOT']).resolve()
def record(identity=None):
    raw=Ed25519PrivateKey.generate().public_key().public_bytes_raw()
    out=dict(status='ISSUED',algorithm='Ed25519',public_key=base64.b64encode(raw).decode(),fingerprint=hashlib.sha256(raw).hexdigest())
    if identity:out['identity']=identity
    return out
class AcceptanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed=tempfile.TemporaryDirectory();cls.template=Path(cls.seed.name)/'fixture'
        generate(cls.template,ROOT)
    @classmethod
    def tearDownClass(cls):cls.seed.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.input=self.base/'inputs';shutil.copytree(self.template,self.input)
        self.out=self.base/'out'
        founder=record('josue-ayala-perez');validator=record()
        issued={'founder':founder,'validator':validator}
        self.paths=[self.base/x for x in ('issued.json','trusted.json','reviewers.json')]
        for p,x in zip(self.paths,[issued,{'founder':founder},{'schema':'mnq.phase15.trusted-reviewers.v1','reviewers':{'A8':{'role':'A8','public_key_hex':base64.b64decode(validator['public_key']).hex()}}}]):p.write_text(json.dumps(x))
    def tearDown(self):self.tmp.cleanup()
    def change(self,name,fn):
        p=self.input/name;data=json.loads(p.read_text());fn(data);p.write_text(json.dumps(data))
    def execute(self,**kw):return run(self.input,self.out,ROOT,*self.paths,**kw)
    def refused(self,**kw):
        with self.assertRaises((ValueError,KeyError,TypeError,AttributeError)):self.execute(**kw)
        self.assertFalse((self.out/'acceptance.json').exists())
    def test_dual_market_full_run(self):
        report=self.execute();self.assertEqual(report['state'],'FIXTURE_PIPELINE_EXECUTED')
        self.assertEqual([x['instrument'] for x in report['market_reports']],['MNQ','ES'])
        self.assertEqual(report['market_reports'][0]['observed_counts']['RECORDED_AFTER_CANDIDATE_DEADLINE'],1)
        self.assertEqual(report['market_reports'][1]['observed_counts']['REJECTION_OR_HOLD_RECORDED_NOT_MISSED'],1)
        self.assertEqual(report['reviewed_proposal_count'],0)
        self.assertTrue(report['restart_duplicate_replay_verified'])
        self.assertEqual(report['production_acceptance'],'BLOCKED')
        self.assertFalse(report['live_connection_verified'])
        self.assertFalse(report['knowledge_release_created'])
        self.assertEqual(load(self.out/'knowledge-plan.json')['items'],[])
    def test_instrument_duplicate(self):
        self.change('manifest.json',lambda x:x['markets'].__setitem__(1,copy.deepcopy(x['markets'][0])));self.refused()
    def test_missing_market(self):
        self.change('manifest.json',lambda x:x['markets'].pop());self.refused()
    def test_wrong_contract(self):
        self.change('ES-bundle.json',lambda x:x.update(contract='MNQH27'));self.refused()
    def test_source_file_mutated(self):
        (self.input/'MNQ-FAKE-market.json').write_text('tampered');self.refused()
    def test_candidate_file_mutated(self):
        (self.input/'ES-FAKE-qualification.json').write_text('tampered');self.refused()
    def test_packet_hash_mismatch(self):
        self.change('MNQ-bundle.json',lambda x:x['journal_binding'].update(packet_sha256='a'*64));self.refused()
    def test_synthetic_label_removed(self):
        self.change('MNQ-bundle.json',lambda x:x.update(synthetic=False));self.refused()
    def test_cannot_use_synthetic_as_historical(self):
        self.change('manifest.json',lambda x:x.update(mode='OPERATOR_SUPPLIED_HISTORICAL'));self.refused()
    def test_untrusted_review_fixture(self):
        self.refused(reviews=[self.input/'manifest.json'])
    def test_live_bridge_refused(self):
        self.change('snapshot.json',lambda x:x['bridge'].update(environment='LIVE'));self.refused()
    def test_agent_trade_permission_refused(self):
        self.change('snapshot.json',lambda x:x['agentContext']['agents'][0].update(trade_permission=True));self.refused()
    def test_output_not_overwritten(self):
        self.out.mkdir();(self.out/'sentinel').write_text('keep');self.refused();self.assertEqual((self.out/'sentinel').read_text(),'keep')
    def test_outside_input_directory_refused(self):
        self.change('manifest.json',lambda x:x.update(snapshot='../issued.json'));self.refused()
    def test_duplicate_json_rejected(self):
        p=self.input/'manifest.json';p.write_text('{"schema":"one","schema":"two"}');self.refused()
    def test_bad_public_pin_refused(self):
        p=self.paths[1];x=json.loads(p.read_text());x['founder']['fingerprint']='0'*64;p.write_text(json.dumps(x));self.refused()
if __name__=='__main__':unittest.main()
