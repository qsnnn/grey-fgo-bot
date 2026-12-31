import copy
import unittest
from astrbot_plugin_food_fgo.material_gap import calculate_gap,gap_html

def card(i,sid,level=80,skills=(8,9,10)):
    return {'id':i,'svtId':sid,'lv':level,**{'skillLv'+str(n):v for n,v in enumerate(skills,1)}}

class MaterialGapTests(unittest.TestCase):
    def setUp(self):
        self.master={'utc':'test-version','items':{'1':'QP','5':'骨','6':'零需求','6999':'结晶'},
                     'servants':{'100100':{'no':1,'skillMaterials':{'8':{'qp':20,'items':[{'itemId':5,'amount':3}]},'9':{'qp':999,'items':[{'itemId':6999,'amount':1}]}}}}}
        self.snapshot={'cache':{'replaced':{'userGame':[{'userId':1,'qp':'17'}],
                       'userItem':[{'itemId':5,'num':2}], 'userSvt':[card(1,100100),card(2,100100,1,(1,1,1))],
                       'userSvtStorage':[card(3,9400000,1)]}}}

    def test_duplicate_copies_count_once_9_to_10_never_charged_and_inventory_subtracted(self):
        report=calculate_gap(self.snapshot,self.master);rows={r['id']:r for r in report['rows']}
        self.assertEqual(report['owned_types'],1)
        self.assertEqual((rows[5]['need'],rows[5]['owned'],rows[5]['gap']),(3,2,1))
        self.assertEqual(rows[1]['gap'],3)
        self.assertEqual(rows[6999]['need'],0)
        self.assertEqual(rows[6]['gap'],0)

    def test_storage_best_copy_and_newest_inventory_win_without_mutating_input(self):
        self.snapshot['cache']['replaced']['userSvtStorage']=[card(9,100100,100,(10,10,10))]
        self.snapshot['cache']['updated']={'userItem':[{'itemId':5,'num':50}]}
        original=copy.deepcopy(self.snapshot);report=calculate_gap(self.snapshot,self.master)
        self.assertEqual(report['already_999'],1)
        self.assertTrue(all(r['need']==0 for r in report['rows']))
        self.assertEqual(next(r['owned'] for r in report['rows'] if r['id']==5),50)
        self.assertEqual(self.snapshot,original)

    def test_unknown_playable_or_missing_cost_never_silently_underestimates(self):
        self.snapshot['cache']['replaced']['userSvt'].append(card(4,100200))
        with self.assertRaisesRegex(ValueError,'新从者'):calculate_gap(self.snapshot,self.master)
        self.snapshot['cache']['replaced']['userSvt'].pop()
        self.master['servants']['100100']['skillMaterials'].pop('8')
        with self.assertRaisesRegex(ValueError,'消耗'):calculate_gap(self.snapshot,self.master)

    def test_html_lists_every_material_escapes_names_and_formats_quantities(self):
        report=calculate_gap(self.snapshot,self.master);report['rows'][1]['name']='<script>bad</script>'
        output=gap_html(report)
        self.assertEqual(output.count('<tr'),len(report['rows'])+1)
        self.assertIn('&lt;script&gt;',output);self.assertNotIn('<script>',output)
        self.assertIn('需求',output);self.assertIn('库存',output);self.assertIn('缺口',output)

if __name__=='__main__':unittest.main()
