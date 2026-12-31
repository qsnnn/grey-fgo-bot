import copy
import unittest
from astrbot_plugin_food_fgo.bond_quartz import calculate,render_html

class BondQuartzTests(unittest.TestCase):
    def snapshot(self,rank=5,cap=10,sid=100100):
        return {'cache':{'serverTime':1000,'replaced':{'userGame':[{'userId':1,'name':'Test'}],
            'userSvt':[{'id':1,'svtId':sid},{'id':2,'svtId':sid}],
            'userSvtStorage':[{'id':3,'svtId':sid}],
            'userSvtCollection':[{'svtId':sid,'friendshipRank':rank,'friendshipExceedCount':cap-(5 if sid==800100 else 10)}],
            'userItem':[{'itemId':1000,'num':2}]}}}
    def master(self,rarity=5,sid=100100):
        return {'version':'test','servants':{str(sid):{'no':1,'name':'Servant','rarity':rarity}}}

    def test_rarity_rewards_including_zero_and_ten_bond_no_quartz(self):
        for rarity,expected in [(5,12),(4,8),(3,4),(2,2),(1,1),(0,8)]:
            r=calculate(self.snapshot(),'ios',self.master(rarity));self.assertEqual(r['basic'],expected)
            self.assertEqual(r['unlocked'],0);self.assertEqual(r['locked'],150)
        self.assertEqual(calculate(self.snapshot(rank=9),'ios',self.master())['basic'],0)

    def test_opened_and_locked_rewards_never_double_count_or_require_unlocked_flame_again(self):
        for rank,cap,opened,locked in [(9,12,60,90),(11,12,30,90),(12,12,0,90),(15,15,0,0),(18,20,0,0)]:
            r=calculate(self.snapshot(rank,cap),'jp',self.master())
            self.assertEqual((r['unlocked'],r['locked']),(opened,locked))
            self.assertEqual(r['extra_flames'],locked//30)
            self.assertEqual(r['available']+r['locked'],r['potential'])

    def test_duplicates_and_storage_count_one_type_and_mash_is_excluded(self):
        snap=self.snapshot(5,10);original=copy.deepcopy(snap);r=calculate(snap,'android',self.master())
        self.assertEqual(len(r['rows']),1);self.assertEqual(snap,original);self.assertEqual(r['flames_owned'],2)
        mash=calculate(self.snapshot(6,10,800100),'ios',self.master(4,800100))
        self.assertEqual(mash['potential'],0);self.assertEqual(mash['extra_flames'],0)

    def test_missing_rank_or_cap_and_unknown_playable_fail_instead_of_guessing(self):
        snap=self.snapshot();snap['cache']['replaced']['userSvtCollection'][0].pop('friendshipExceedCount')
        with self.assertRaises(ValueError):calculate(snap,'ios',self.master())
        with self.assertRaises(ValueError):calculate(self.snapshot(sid=100200),'ios',self.master())

    def test_td_material_is_not_a_bond_servant(self):
        snap=self.snapshot();snap['cache']['replaced']['userSvtStorage'].append({'id':4,'svtId':101001})
        master=self.master();master['nonBondIds']={'101001':{'type':'svtMaterialTd'}}
        result=calculate(snap,'ios',master)
        self.assertEqual(len(result['rows']),1);self.assertEqual(result['potential'],162)
        snap['cache']['replaced']['userSvtStorage'].append({'id':5,'svtId':199999})
        with self.assertRaisesRegex(ValueError,'199999'):calculate(snap,'ios',master)

    def test_full_html_contains_every_servant_and_escapes_untrusted_names(self):
        master=self.master();master['servants']['100100']['name']='<script>bad</script>'
        r=calculate(self.snapshot(),'ios',master);text=render_html(r)
        self.assertNotIn('<script>',text);self.assertIn('&lt;script&gt;',text)
        self.assertEqual(text.count('<tr>'),len(r['rows'])+1);self.assertIn('不会自动消耗梦火',text)

if __name__=='__main__':unittest.main()
