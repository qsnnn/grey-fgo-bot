import threading,time,unittest
from support_queue import TaskQueue,QueueFull,DuplicateAccount

def wait(predicate,timeout=8):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  if predicate():return
  time.sleep(.01)
 raise AssertionError('timed out')
def credentials(i):return {'account':'account'+str(i),'password':'test-only','server':'ios'}
class QueueTests(unittest.TestCase):
 def test_200_jobs_are_queued_and_limited_to_10(self):
  gate=threading.Event();lock=threading.Lock();counts={'active':0,'max':0,'done':0}
  def query(c,cb,cancel):
   with lock:counts['active']+=1;counts['max']=max(counts['active'],counts['max'])
   gate.wait(5)
   with lock:counts['active']-=1;counts['done']+=1
   return {'rows':[]}
  q=TaskQueue(query)
  try:
   tokens=[q.submit(credentials(i)) for i in range(200)];wait(lambda:len(q.active)==10)
   self.assertEqual(sum(q.snapshot(t)['status']=='queued' for t in tokens),190)
   self.assertEqual(q.snapshot(tokens[-1])['position'],190)
   with self.assertRaises(QueueFull):q.submit(credentials(201))
   with self.assertRaises(DuplicateAccount):q.submit(credentials(0))
   gate.set();wait(lambda:all(q.snapshot(t)['status']=='complete' for t in tokens))
   self.assertEqual(counts['done'],200);self.assertLessEqual(counts['max'],10)
   self.assertNotIn('password',str(q.snapshot(tokens[0])))
  finally:gate.set();q.close()
 def test_verification_releases_capacity_and_resume_reacquires(self):
  proof={'challenge':'abc','validate':'valid','seccode':'proof'};gate=threading.Event()
  def query(c,callback,cancel):
   if c['account']=='account0':self.assertEqual(callback({'gt':'gt','challenge':'abc'}),proof)
   else:gate.wait(5)
   return {'rows':[]}
  q=TaskQueue(query,workers=1)
  try:
   t=q.submit(credentials(0));wait(lambda:q.snapshot(t)['status']=='verification');other=q.submit(credentials(1));wait(lambda:q.snapshot(other)['status']=='running')
   q.verify(t,{'id':q.snapshot(t)['challenge']['id'],'proof':proof});wait(lambda:q.snapshot(t)['status']=='resuming');self.assertEqual(len(q.active),1)
   gate.set();wait(lambda:q.snapshot(t)['status']=='complete');self.assertEqual(q.snapshot(other)['status'],'complete')
  finally:gate.set();q.close()
 def test_cancel_queued_and_verification_and_expiry(self):
  gate=threading.Event();called=[]
  def query(c,callback,cancel):called.append(c['account']);gate.wait(5);return {'rows':[]}
  q=TaskQueue(query,workers=1)
  try:
   a=q.submit(credentials(0));wait(lambda:q.snapshot(a)['status']=='running');b=q.submit(credentials(1));q.cancel(b)
   self.assertEqual(q.snapshot(b)['status'],'cancelled');self.assertEqual(q.jobs[b]['credentials'],{})
   c=q.submit(credentials(2));q.jobs[c]['expires']=0;self.assertIsNone(q.snapshot(c));gate.set();wait(lambda:q.snapshot(a)['status']=='complete');self.assertEqual(called,['account0'])
  finally:gate.set();q.close()
if __name__=='__main__':unittest.main()
