import base64
import gzip
import json
import unittest
from unittest.mock import Mock, patch

from test_connect_agent import agent

worker = agent.worker


class HistoryQueueTests(unittest.TestCase):
    def test_disjoint_reads_and_overlap(self):
        arc=object.__new__(worker.SummonArchive)
        arc.pools={}
        arc.save=Mock()
        gid='5003806'
        def add(numbers):
            rows=[dict(gachaId=gid,idx=i+1,giftType=1,num=1,createdAt=100+n,
                       objectId=604900,userGachaHistoryId=3*n)
                  for i,n in enumerate(reversed(numbers))]
            arc.merge(rows,{gid:10},{gid:100},gid)
            partial=arc.export({gid:10},partial=True)
            runs=arc.run_starts(partial)
            raw=json.dumps({'cache':dict(summonPartial=partial,summonRuns=runs)}).encode()
            clear=json.loads(gzip.decompress(base64.b64decode(agent.strength_snapshot(base64.b64encode(raw)))))
            return clear['cache']['summonRuns']
        self.assertEqual(add([2,3,4]),[[5003806,3,[0]]])
        self.assertEqual(add([7,8]),[[5003806,5,[0,3]]])
        self.assertEqual(add([4,5,6,7]),[[5003806,7,[0]]])

    def test_recent_rotation_and_resume(self):
        now = 1798689600
        counts = {'5003695': 11, '5004541': 717, '5004503': 11,
                  '5004522': 11, '59000004': 11}
        counts.update({str(5003800+i): 1 for i in range(18)})
        starts = {g: now-1000-i for i,g in enumerate(counts)}
        starts['5003695'] = now-54*86400
        cache = {'replaced': {
            'userGame': [{'friendCode':'123'}],
            'userGacha': [dict(gachaId=g, num=n, createdAt=starts[g]) for g,n in counts.items()],
            'userGachaPickupCollateral': [dict(type='1',rarity='5',getNum='1',createdAt=starts['5003695'])]}}
        src = base64.b64encode(json.dumps({'cache': cache}).encode()).decode()
        arc = object.__new__(worker.SummonArchive)
        arc.pools = {}
        arc.save = Mock()
        store = Mock()
        store.load.return_value = {'server':'ios','game_session':{'friend_uid':'123','server':'ios'}}
        def read(*args):
            if args[-1] != '5003695':
                return []
            return [dict(gachaId='5003695',idx=i+1,giftType=1,num=1,
                         objectId=2501400 if i==2 else 9403880,
                         createdAt=starts['5003695'],userGachaHistoryId=1)
                    for i in range(11)]
        def run():
            result=worker.with_history('test',dict(kind='statistics',server='ios',friend_uid='123',data=src))
            return json.loads(gzip.decompress(base64.b64decode(agent.strength_snapshot(result['data']))))['cache']
        with patch.object(worker,'AccountStore',return_value=store), patch.object(worker,'SummonArchive',return_value=arc), \
             patch.object(worker,'GameClient'), patch.object(worker,'load_profile'), \
             patch.object(worker.time,'time',return_value=now),patch.object(worker.time,'sleep'), \
             patch.object(worker,'read_summon_history',side_effect=read) as fetch:
            first=run()
            calls=[c.args[-1] for c in fetch.call_args_list]
            self.assertLess(calls.index('5003695'),6)
            self.assertEqual(len(calls),16)
            self.assertEqual(first['summonPending'],7)
            self.assertEqual(first['summonHistory'][0][2][2][0],2501400)
            second=run()
            self.assertNotIn('summonPending',second)
            self.assertEqual(second['summonHistory'],first['summonHistory'])
            self.assertCountEqual([c.args[-1] for c in fetch.call_args_list],list(counts))
