"""Synthetic-only tests; no real agent performance is inferred."""
import copy,json,os,shutil,sys,tempfile,unittest
from pathlib import Path
from datetime import timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from phase18_benchmark import *
from make_demo import test_keys,make_response,make_review,sign,DEMO_NOW
ROOT=Path(os.environ['MNQ_PHASE18_DEMO_ROOT']).resolve()
NOW=DEMO_NOW
OPEN=iso(NOW-timedelta(hours=1))
ANSWER=NOW-timedelta(minutes=40)
REVIEW=NOW-timedelta(minutes=20)
class TestBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=[ROOT/(d+'-result') for d in ['2026-12-15','2026-12-16','2026-12-17']]
        cls.cur=[ROOT/(d+'-result') for d in ['2026-12-19','2026-12-20','2026-12-21']]
        cls.c,cls.private=assemble(cls.base,OPEN,NOW)
        cls.c2,cls.private2=assemble(cls.cur,OPEN,NOW)
    def setUp(self):
        self.keys,self.issued,self.trusted,_=test_keys()
    def response(self,case=None,role='A1',classification=None,c=None,when=ANSWER):
        case=case or next(iter(self.private.values()))
        return make_response(c or self.c,case,role,classification or case['label'],self.keys,self.issued,when)
    def review(self,sub,c=None,when=REVIEW):
        return make_review(c or self.c,sub,self.keys,self.issued,when)
    def result(self,sub=None,review=None,ch=None,private=None):
        sub=[] if sub is None else sub;ch=ch or self.c
        return score(ch,self.private if private is None else private,sub,review,self.issued,self.trusted,NOW)
    def matrix(self,wrong=False,ch=None,private=None):
        ch=ch or self.c;private=private or self.private
        return [self.response(case=c,classification=next(x for x in LABELS if x!=c['label']) if wrong else c['label'],c=ch) for c in private.values()]
    def rows(self,r,role):return [x for x in r['role_metrics'] if x['role']==role]
    def test_complete_challenge_uses_24_cases(self):
        self.assertEqual(len(self.c['cases']),24);self.assertTrue(all('label' not in x for x in self.c['cases']))
        self.assertEqual(len(self.c['sessions']),3)
    def test_scores_absent_without_review(self):
        r=self.result();self.assertEqual(r['review_state'],'AWAITING_INDEPENDENT_SIGNED_BENCHMARK_REVIEW')
        self.assertTrue(all(x['accuracy'] is None for x in r['role_metrics']))
    def test_signed_responses_without_review_refused(self):
        with self.assertRaises(BenchmarkError):self.result([self.response()])
    def test_signed_sample_under_minimum(self):
        s=[self.response()];r=self.result(s,self.review(s));self.assertTrue(all(x['accuracy'] is None for x in self.rows(r,'A1')))
    def test_per_market_scores_only_after_threshold(self):
        s=self.matrix();r=self.result(s,self.review(s))
        self.assertEqual([x['accuracy'] for x in self.rows(r,'A1')],[1.0,1.0])
        self.assertTrue(all(x['eligible']==12 for x in self.rows(r,'A1')))
        self.assertEqual(r['review_state'],'SYNTHETIC_SIGNED_DEMONSTRATION_ONLY')
    def test_no_live_or_learning_claim(self):
        s=self.matrix();r=self.result(s,self.review(s))
        self.assertFalse(r['autoApply']);self.assertFalse(r['live_performance_verified']);self.assertEqual(r['production_acceptance'],'BLOCKED')
    def test_views_unmapped_roles_cannot_score(self):
        r=self.result();self.assertEqual({x['role'] for x in r['role_metrics'] if x['state']=='NO_PINNED_IDENTITY'},{'SCOUT','GUARDIAN','ENFORCER','TEACHER'})
    def test_response_signature_tamper(self):
        s=[self.response()];s[0]['classification']='ABSTAIN'
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_duplicate_answer_refused(self):
        a=self.response();s=[a,a]
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_wrong_challenge_id_refused(self):
        s=[self.response(c=self.c2)]
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_review_exactly_binds_answers(self):
        s=self.matrix()
        with self.assertRaises(ValueError):self.result(s,self.review(s[:-1]))
    def test_wrong_reviewer_signature(self):
        s=[self.response()];r=self.review(s);r['signature']='0'*128
        with self.assertRaises(ValueError):self.result(s,r)
    def test_review_scope_does_not_promote_synthetic(self):
        s=[self.response()];r=self.review(s);b={k:v for k,v in r.items() if k!='signature'}
        b['attestation']='ORIGINAL_SOURCE_RECONCILED_AND_BLIND_RUBRIC_PROCEDURE_ATTESTED'
        with self.assertRaises(ValueError):self.result(s,sign(b,self.keys['zelator'],SEAL_DOMAIN))
    def test_review_predates_answer(self):
        s=[self.response()]
        with self.assertRaises(ValueError):self.result(s,self.review(s,when=ANSWER-timedelta(seconds=1)))
    def test_answer_predates_open(self):
        s=[self.response(when=NOW-timedelta(hours=2))]
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_future_review_refused(self):
        s=[self.response()]
        with self.assertRaises(ValueError):self.result(s,self.review(s,when=NOW+timedelta(seconds=1)))
    def test_unmapped_role_claim_refused(self):
        s=[self.response()];s[0]['role']='TEACHER'
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_extra_free_text_refused(self):
        s=[self.response()];s[0]['instruction']='fixture extraneous field'
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_key_alias_different_roles_refused(self):
        self.issued['market-data']=self.issued['director'];s=[self.response()]
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_reviewer_key_must_be_distinct(self):
        self.issued['validator']=self.issued['zelator'];s=[self.response()]
        with self.assertRaises(ValueError):self.result(s,self.review(s))
    def test_abstention_not_in_accuracy_denominator(self):
        c=next(iter(self.private.values()));s=[self.response(case=c,classification='ABSTAIN')]
        r=self.result(s,self.review(s));row=next(x for x in self.rows(r,'A1') if x['instrument']==c['instrument'])
        self.assertEqual((row['returned'],row['abstained'],row['answered']),(1,1,0));self.assertIsNone(row['accuracy'])
    def test_disagreement_no_majority(self):
        c=next(iter(self.private.values()));s=[self.response(case=c),self.response(case=c,role='A2',classification=next(v for v in LABELS if v!=c['label']))]
        r=self.result(s,self.review(s));self.assertEqual(r['disagreements'][0]['disposition'],'INVESTIGATE_NO_MAJORITY_VOTE')
    def test_recurring_errors_are_investigations_only(self):
        s=self.matrix(wrong=True);r=self.result(s,self.review(s))
        self.assertEqual(len(r['recurring_error_investigations']),2)
        self.assertTrue(all(x['distinct_error_days']==3 and x['action']=='INVESTIGATE_ONLY' for x in r['recurring_error_investigations']))
    def test_comparison_full_matched_cohorts(self):
        a=self.matrix(wrong=True);b=self.matrix(ch=self.c2,private=self.private2)
        prev=self.result(a,self.review(a));cur=self.result(b,self.review(b,c=self.c2),self.c2,self.private2)
        comp=compare(prev,cur)
        self.assertEqual([x['accuracy_delta_percentage_points'] for x in comp['rows'] if x['role']=='A1'],[100,100])
        self.assertFalse(comp['causal_improvement_verified'])
    def test_comparison_incomplete_coverage_refused_rate(self):
        a=self.matrix();b=self.matrix(ch=self.c2,private=self.private2)[:-1]
        prev=self.result(a,self.review(a));cur=self.result(b,self.review(b,c=self.c2),self.c2,self.private2)
        comp=compare(prev,cur)
        self.assertIn('NOT_COMPARABLE',[x['state'] for x in comp['rows'] if x['role']=='A1'])
    def test_comparison_same_cohort_refused(self):
        s=self.matrix();r=self.result(s,self.review(s))
        with self.assertRaises(ValueError):compare(r,r)
    def test_duplicate_session_refused(self):
        with self.assertRaises(ValueError):assemble([self.base[0],self.base[0]],OPEN,NOW)
    def test_modified_replay_report_refused(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)/'session';shutil.copytree(self.base[0],tmp);p=tmp/'MNQ-replay.json'
            r=load(p);r['findings'][0]['status']='REJECTION_OR_HOLD_RECORDED_NOT_MISSED';p.write_text(json.dumps(r))
            with self.assertRaises(ValueError):assemble([tmp],OPEN,NOW)
    def test_modified_evidence_packet_refused(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)/'session';shutil.copytree(self.base[0],tmp);p=tmp/'evidence.json'
            r=load(p);r['journal']['total']=99;p.write_text(json.dumps(r))
            with self.assertRaises(ValueError):assemble([tmp],OPEN,NOW)
    def test_missing_acceptance_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):assemble([d],OPEN,NOW)
if __name__=='__main__':unittest.main()
