import unittest
from scripts.evaluate_correction_holdout import score,summarize
from test_moving_vio_handoff import pose


class HoldoutTests(unittest.TestCase):
    def test_strictly_previous_candidate_only(self):
        vio=[pose(t,t,'global') for t in (1,2,3,4)]
        truth=[pose(t,t) for t in (1,2,3,4)]
        trace=[{'timestamp_ns':t*10**9,'candidate':candidate} for t,candidate in
               [(1,(.2,0,0)),(2,None),(3,(.4,0,0)),(4,(0,0,0))]]
        result=score(trace,vio,truth,{'map_from_vio':(0,0,0),'start_ns':10**9,'stop_ns':4*10**9},(0,0,0))
        self.assertEqual(len(result),2)
        self.assertAlmostEqual(result[0]['shadow_error_m'],.2)
        self.assertAlmostEqual(result[1]['shadow_error_m'],.4)
        self.assertEqual(summarize(result)['worsened_pairs'],2)

    def test_future_or_stale_candidate_not_scored(self):
        trace=[{'timestamp_ns':10**9,'candidate':(0,0,0)},
               {'timestamp_ns':3*10**9,'candidate':None}]
        self.assertEqual(score(trace,[],[],{'map_from_vio':(0,0,0),'start_ns':0,'stop_ns':4*10**9},(0,0,0)),[])
        self.assertEqual(summarize([]),{'pairs':0})
