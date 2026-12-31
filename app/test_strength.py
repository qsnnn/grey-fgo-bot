import unittest,json
from astrbot_plugin_food_fgo.strength import ROOT,score,calculate,render_html
from astrbot_plugin_food_fgo.group_policy import classify,permission_fields

class StrengthTests(unittest.TestCase):
    def test_curves(self):
        for db in json.loads((ROOT/'strength-data.json').read_bytes()).values():
            for row in db.values():
                vals=[score(row,i) for i in range(7)]
                self.assertEqual(vals,sorted(vals))
                self.assertEqual(len(set(vals[:6])),6)
                self.assertEqual(vals[0],0)
                self.assertEqual(vals[5],vals[6])
                self.assertEqual(vals[5],row['base'])
            o=db['2800100']
            self.assertTrue(o['core'])
            self.assertGreater(score(o,1),75)
            self.assertGreater(score(o,5)-score(o,1),18)
            self.assertEqual(db['100100']['curve'],[400,500,550,575,600])
            self.assertTrue(all(not r['core'] for r in db.values() if r['used']<100))
    def test_ownership(self):
        def card(i,n):return dict(id=i,svtId=2800100,treasureDeviceLv1=n)
        r=calculate(dict(cache=dict(replaced=dict(userSvt=[card(1,1)],userSvtStorage=[card(2,3)]),updated=dict(userSvt=[card(1,2)]))),'android')
        self.assertEqual([x['lv'] for x in r['rows']],[3])
        self.assertNotIn('2800100',[x['sid'] for x in r['missing']])
        r=calculate(dict(cache=dict(updated=dict(userSvt=[card(1,9)]))),'jp')
        self.assertEqual(r['rows'][0]['lv'],5)
        self.assertNotIn('未持有的核心辅助',render_html(r))
        with self.assertRaises(ValueError):calculate({},'ios')
    def test_catalog_one(self):
        for region,server in (('CN','ios'),('JP','jp')):
            db=json.loads((ROOT/'strength-data.json').read_bytes())[region]
            ids=[int(s) for s,v in db.items() if v['rarity']==5 and not v['core'] and v['base']<35 and 0<v['used']<100]
            cards=[dict(id=i,svtId=s,treasureDeviceLv1=1) for i,s in enumerate(ids[:4]+[2800100])]
            cards[1]['treasureDeviceLv1']=2
            del cards[2]['treasureDeviceLv1']
            data=dict(userSvt=cards,userSvtStorage=[],userSvtCollection=[dict(svtId=ids[4],status=2)],
                      userDeck=[dict(deckInfo=dict(svts=[dict(userSvtId=3)]))])
            r=calculate(dict(cache=dict(replaced=data)),server)
            self.assertEqual(r['catalog_one'],1)
            self.assertEqual([x['sid'] for x in r['rows'] if x['catalog_one']],[str(ids[0])])
            self.assertIn('图鉴一宝<b>1 骑',render_html(r))
            self.assertNotIn('仅图鉴',render_html(r))
            cards.append(dict(id=6,svtId=ids[0],treasureDeviceLv1=3))
            self.assertEqual(calculate(dict(cache=dict(replaced=data)),server)['catalog_one'],0)

    def test_total(self):
        for region,server in (('CN','ios'),('JP','jp')):
            db=json.loads((ROOT/'strength-data.json').read_bytes())[region]
            units=[dict(id=i,svtId=int(s),treasureDeviceLv1=1+i%5) for i,s in enumerate(db)]
            del units[0]['treasureDeviceLv1']
            collection=[dict(svtId=x['svtId'],status=2) for x in units]
            r=calculate(dict(cache=dict(replaced=dict(userSvt=units[:-2],userSvtStorage=units[-2:-1],userSvtCollection=collection)) ),server)
            self.assertEqual(len(r['rows']),len(db))
            self.assertTrue(all(x['points']>0 for x in r['rows']))
            self.assertEqual((r['archived'],r['unknown']),(1,1))
            self.assertAlmostEqual(sum(r['sums'].values()),r['total'])
            self.assertAlmostEqual(r['active']+r['collection'],r['total'])
            self.assertTrue(all(r['sums'].values()))
    def test_only_five_star_display(self):
        for region,server in [('CN','ios'),('JP','jp')]:
            db=json.loads((ROOT/'strength-data.json').read_bytes())[region]
            cards=[dict(id=k+1,svtId=int(next(s for s,v in db.items() if v['rarity']==k)),treasureDeviceLv1=1) for k in range(6)]
            def report(units):
                return calculate(dict(cache=dict(replaced=dict(userSvt=units,userSvtStorage=[]))),server)
            mixed=report(cards)
            html=render_html(mixed)
            self.assertEqual(len(mixed['rows']),6)
            self.assertEqual(html.count('<article>'),1)
            self.assertIn('仅展示五星',html)
            self.assertIn(f"{mixed['total']:,.1f} ",html)
            self.assertAlmostEqual(mixed['total'],report(cards[:5])['total']+report(cards[5:])['total'])
            low=render_html(report(cards[:5]))
            self.assertIn('暂无可展示',low)
            self.assertNotIn('升宝提升',low)
            self.assertNotIn('<article>',low)
            self.assertIn('青石出品',low)
            snap=dict(cache=dict(replaced=dict(userSvt=cards,userSvtStorage=[])))
            five=calculate(snap,server,five_only=True)
            self.assertEqual(five['total'],mixed['sums'][5])
            self.assertEqual(len(five['rows']),1)
            self.assertNotIn('总分包含全部星级',render_html(five))
            self.assertIn('五星总评分',render_html(five))
            snap['cache']['replaced']['userSvt']=cards[:5]
            self.assertEqual(calculate(snap,server,five_only=True)['total'],0)
            snap['cache']['replaced']['userSvtCollection']=[dict(svtId=x['svtId'],status=2) for x in cards]
            archived=calculate(snap,server,five_only=True)
            self.assertEqual(archived['archived'],0)
            self.assertEqual(archived['total'],0)
            self.assertIn('五星强度排行',render_html(five))
            self.assertNotIn('升宝提升',render_html(five))
            self.assertEqual(archived['total'],archived['collection'])

    def test_permissions(self):
        for cmd in ('抓包-强度5星','抓包-强度五星 日服1','抓包-强度5星 国服2 安卓','抓包-强度','/抓包－强度 日服1','FGO 抓包-强度 国服2 安卓'):
            self.assertEqual(classify(cmd),'capture_strength')
        self.assertFalse(permission_fields({},{'capture_default':False})[1]['capture_strength'])
