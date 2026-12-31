import tempfile,time,json,unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
from types import SimpleNamespace
from astrbot_plugin_food_fgo.group_daily import DailyReports,clean_text,TZ,group_display_name
from astrbot_plugin_food_fgo.group_policy import GroupPolicy
from astrbot_plugin_food_fgo.daily_runtime import analyze,display_names,earliest_quote,quote_key
class DailyTests(unittest.TestCase):
 def test_raw_group_card_precedes_qq_nickname_even_when_sdk_drops_it(self):
  raw=SimpleNamespace(raw_data={'author':{'member_nickname':'本群名片','username':'QQ昵称'}},author=SimpleNamespace(username='QQ昵称'))
  self.assertEqual(group_display_name(raw,'框架昵称'),'本群名片')
  raw.raw_data={'author':{'member_nickname':'  ','username':'QQ昵称'}}
  self.assertEqual(group_display_name(raw,'框架昵称'),'QQ昵称')
  self.assertEqual(group_display_name(SimpleNamespace(raw_data=None),'框架昵称'),'框架昵称')
 def test_display_names_whole_tokens_and_no_recursive_substitution(self):
  self.assertEqual(display_names('P1和P10讨论，P2回复P99；AP1和P10X不变',{'P1':'群友P2','P10':'小十','P2':'小二'}),'群友P2和小十讨论，小二回复某位群友；AP1和P10X不变')
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.policy=GroupPolicy(self.root/'policy.sqlite');self.g='g'*32;self.h='h'*32;self.policy.observe(self.g,enabled=True);self.policy.observe(self.h,enabled=True);self.store=DailyReports(self.root,self.policy)
 def enable(self):self.store.configure(self.g,dict(enabled=True,subscribed=False,send_at='19:00',revision=-1))
 def analyze_quotes(self,snapshot,quotes):
  output={'choices':[{'message':{'content':json.dumps({'overview':'测试概览','quotes':quotes})}}]}
  class Reply:
   def __enter__(self):return self
   def __exit__(self,*a):pass
   def read(self,n):return json.dumps(output).encode()
  class Opener:
   def open(self,*a,**kw):return Reply()
  with patch('urllib.request.build_opener',return_value=Opener()):return analyze(snapshot,{'model':'test','api_base':'https://example.test/v1','key':'synthetic'})
 def test_first_speaker_outside_model_sample_gets_credit(self):
  rows=[dict(body='独立消息'+str(i),sender='other',name='其他人',at=i,event_id=str(i)) for i in range(239)]
  rows.extend([dict(body='这就是规划的魅力',sender='first',name='最先发言者',at=239,event_id='original'),dict(body='这就是规划的魅力',sender='repeat',name='复述者',at=240,event_id='copy')])
  result=self.analyze_quotes({'rows':rows},[{'message_id':'m240','text':'这就是规划的魅力'}])
  self.assertEqual(result['sampled'],240)
  self.assertEqual(result['quotes'][0]['name'],'最先发言者')
  self.assertEqual(result['quotes'][0]['source_event_id'],'original')
 def test_history_credit_and_repeated_quotes_are_deduplicated(self):
  old=dict(body='这就是规划的魅力！',sender='first',name='前日作者',at=1,event_id='older')
  rows=[dict(body='这就是规划的魅力。',sender='copy',name='甲',at=10),dict(body='这就是规划的魅力！',sender='again',name='乙',at=11)]
  result=self.analyze_quotes({'rows':rows,'origin_rows':[rows[1],old,rows[0]]},[{'message_id':'m1','text':rows[0]['body']},{'message_id':'m2','text':rows[1]['body']}])
  self.assertEqual(len(result['quotes']),1)
  self.assertEqual(result['quotes'][0]['name'],'前日作者')
  self.assertEqual(result['quotes'][0]['source_at'],1)
 def test_explicit_quotes_without_original_do_not_get_false_credit(self):
  for text in ['> 这就是规划的魅力','甲说：“这就是规划的魅力”','“这就是规划的魅力”','引用：这就是规划的魅力']:
   self.assertIsNone(earliest_quote('这就是规划的魅力',[dict(body=text,at=1)]))
   self.assertIsNone(earliest_quote('这就是规划的魅力',[dict(body=text,at=1),dict(body='这就是规划的魅力',at=2)]))
  self.assertNotEqual(quote_key('1.2个'),quote_key('12个'))
  self.assertIsNone(earliest_quote('这就是规划的魅力',[dict(body='提前规划确实很好',at=1)]))
 def test_quote_history_keeps_period_counts_and_group_scope(self):
  self.enable();now=time.time()
  self.store.ingest(self.g,'oldquote','u','前日作者','这就是规划的魅力',False,now-2*86400)
  self.store.ingest(self.g,'too_old','older','三日前作者','这就是规划的魅力',False,now-2*86400-1)
  self.store.ingest(self.g,'copy','v','今日复述者','这就是规划的魅力',False,now-10)
  self.store.configure(self.h,dict(enabled=True,subscribed=False,send_at='19:00',revision=-1))
  self.store.ingest(self.h,'outside','w','其他群','这就是规划的魅力',False,now-3*86400)
  snapshot=self.store.snapshot(self.g,1,now=now)
  self.assertEqual(snapshot['total'],1);self.assertEqual(len(snapshot['origin_rows']),2)
  self.assertEqual({r['event_id'] for r in snapshot['origin_rows']},{'oldquote','copy'})
  self.assertEqual(len(self.store.snapshot(self.g,7,now=now)['origin_rows']),2)
  self.assertEqual({r['group_id'] for r in snapshot['origin_rows']},{self.g})
  result=self.analyze_quotes(snapshot,[{'message_id':'m1','text':'这就是规划的魅力'}])
  self.assertEqual(result['quotes'][0]['name'],'前日作者')
 def test_opt_in_scope_and_deduplication(self):
  self.assertFalse(self.store.ingest(self.g,'1','u','甲','hello',False));self.enable()
  self.assertTrue(self.store.ingest(self.g,'1','u','甲','你好',False));self.assertFalse(self.store.ingest(self.g,'1','u','甲','重复',True));self.store.ingest(self.g,'2','v','乙','FGO',True)
  self.assertFalse(self.store.ingest(self.h,'3','v','乙','other group',False))
  s=self.store.snapshot(self.g);self.assertEqual((s['total'],s['participants'],s['average'],s['ordinary']),(2,2,2.5,1));self.assertEqual(sum(s['hours']),2)
 def test_sensitive_text_is_not_stored(self):
  text=clean_text('password=secret sk-123456789012345 https://192.0.2.1/connect#abcdef')
  for raw in ['secret','sk-123456789012345','#abcdef']:self.assertNotIn(raw,text)
 def test_retention(self):
  self.enable();self.assertFalse(self.store.ingest(self.g,'old','u','甲','past',False,time.time()-8*86400))
  with self.store.db() as db:db.execute('INSERT INTO messages VALUES(?,?,?,?,?,?,?)',(self.g,'old',time.time()-8*86400,'u','甲','past',0))
  self.store.schedule();self.assertEqual(self.store.snapshot(self.g,7)['total'],0)
 def test_schedule_once_and_group_off(self):
  self.store.configure(self.g,dict(enabled=True,subscribed=True,send_at='19:00',revision=-1));now=datetime.now(TZ).replace(hour=19,minute=0,second=1,microsecond=0).timestamp();self.store.schedule(now);self.store.schedule(now+15)
  job=self.store.claim();self.assertIsNotNone(job);self.assertIsNone(self.store.claim());self.store.finish(job,'已发送');self.assertTrue(self.store.settings(self.g)['last_sent'])
 def test_model_evidence_and_exact_quotes(self):
  self.enable();self.store.ingest(self.g,'1','u','甲','今天材料够了',False);s=self.store.snapshot(self.g)
  output={'choices':[{'message':{'content':json.dumps({'overview':'P1讨论素材','topics':[{'title':'P1的材料','summary':'P1讨论材料库存','evidence_ids':['m1']},{'title':'编造','summary':'无证据','evidence_ids':['missing']}],'quotes':[{'message_id':'m1','text':'今天材料够了'},{'message_id':'m1','text':'我抽到了五星'}],'honors':[{'speaker':'P1','title':'素材规划员','reason':'P1分享了材料库存。','evidence_ids':['m1']},{'speaker':'P1','title':'重复称号','reason':'重复','evidence_ids':['m1']},{'speaker':'P2','title':'虚构成员','reason':'无此成员','evidence_ids':['m1']},{'speaker':'P1','title':'无证据','reason':'缺失','evidence_ids':['missing']}]})}}]}
  class Reply:
   def __enter__(self):return self
   def __exit__(self,*a):pass
   def read(self,n):return json.dumps(output).encode()
  class Opener:
   def open(self,*a,**kw):return Reply()
  with patch('urllib.request.build_opener',return_value=Opener()):result=analyze(s,{'model':'test','api_base':'https://example.test/v1','key':'synthetic'})
  self.assertEqual(len(result['topics']),1);self.assertEqual([q['text'] for q in result['quotes']],['今天材料够了']);self.assertEqual(s['total'],1)
  self.assertEqual(result['honors'],[{'name':'甲','title':'素材规划员','reason':'甲分享了材料库存。'}]);self.assertEqual(result['overview'],'甲讨论素材');self.assertEqual(result['topics'][0]['title'],'甲的材料');self.assertEqual(result['topics'][0]['summary'],'甲讨论材料库存')
if __name__=='__main__':unittest.main()
