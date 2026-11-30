import tempfile,shutil,unittest
from pathlib import Path
from app import db
from app.config import DB_PATH
from app.approvals import manager_inbox,decide,notifications
from app.rag_eval import retrieval_eval
from app.retriever import Retriever
class ApprovalsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=db.DB_PATH;db.DB_PATH=str(Path(self.tmp.name)/'test.db');shutil.copy(DB_PATH,db.DB_PATH)
 def tearDown(self):db.DB_PATH=self.old;self.tmp.cleanup()
 def test_approval_authorization_atomic_and_once(self):
  with db.conn() as c:
   req=c.execute("INSERT INTO leave_requests(employee_id,leave_type,start_date,end_date,status) VALUES('E001','Annual','2027-01-04','2027-01-05','Pending')").lastrowid
  self.assertTrue(any(x['id']==req for x in manager_inbox('E002')))
  with self.assertRaises(ValueError):decide('E006',req,'Approved')
  decide('E002',req,'Approved')
  with self.assertRaises(ValueError):decide('E002',req,'Approved')
  with db.conn() as c:
   self.assertEqual(c.execute("SELECT balance_days FROM leave_balances WHERE employee_id='E001' AND leave_type='Annual'").fetchone()[0],9)
  self.assertEqual(len(notifications('E001')),1)
 def test_retrieval_golden(self):
  result=retrieval_eval(Retriever(),'keyword');self.assertEqual(result['total'],30)
  self.assertGreater(result['hits'],0)
if __name__=='__main__':unittest.main()

class HybridTests(unittest.TestCase):
 def test_vector_threshold_rejects_distant_match(self):
  from unittest.mock import patch
  with patch.dict('os.environ',{'USE_CHROMA':'0'}):r=Retriever()
  class Col:
   def query(self,**kwargs):return {'ids':[[r.chunks[0]['id']]],'distances':[[9.0]]}
  r.col=Col()
  self.assertEqual(r.search('xylophonequasar',mode='hybrid'),[])
 def test_followup_contains_previous_question(self):
  from app.retriever import rewrite_followup
  q=rewrite_followup('what about sick leave?',[{'role':'user','content':'How many annual leave days carry forward?'}])
  self.assertIn('carry forward',q);self.assertIn('sick leave',q)
