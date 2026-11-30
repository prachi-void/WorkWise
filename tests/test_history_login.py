import tempfile,shutil,unittest
from pathlib import Path
from unittest.mock import patch
from app import db
from app.config import DB_PATH
from app.auth import create_credentials,authenticate
from app.agent import chat
from app.retriever import Retriever
class HistoryLoginTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=db.DB_PATH;db.DB_PATH=str(Path(self.tmp.name)/'db.sqlite');shutil.copy(DB_PATH,db.DB_PATH)
 def tearDown(self):db.DB_PATH=self.old;self.tmp.cleanup()
 def test_login_and_history_isolation(self):
  create_credentials('E001','long-test-passphrase')
  self.assertIsNone(authenticate('priya.sharma@acme.example','incorrect'))
  e=authenticate('priya.sharma@acme.example','long-test-passphrase');self.assertEqual(e['id'],'E001')
  with patch.dict('os.environ',{'USE_CHROMA':'0'}):r=Retriever()
  for year,amount in [('2022','14 days'),('2026','18 days')]:
   hits=r.search('annual leave '+year);self.assertIn(amount,hits[0]['text']);self.assertTrue(all(x['version']==year for x in hits))
  self.assertEqual(r.search('annual leave 2020'),[])
  with db.conn() as c:self.assertEqual(c.execute('select count(*) from employees').fetchone()[0],7)
 def test_generic_harassment_uses_policy(self):
  with db.conn() as c:e=dict(c.execute("select * from employees where id='E001'").fetchone())
  with patch.dict('os.environ',{'USE_CHROMA':'0'}):r=Retriever()
  answer,meta=chat(e,[],'what our policy ssays about harassments?',r)
  self.assertIn('zero tolerance',answer.lower());self.assertTrue(meta.get('evidence'))
if __name__=='__main__':unittest.main()
