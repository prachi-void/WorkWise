"""Offline tests for demo graph, confirmation, and public search routing."""
import shutil, tempfile, unittest
from unittest.mock import patch
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS
from app import db
from app.config import DB_PATH
from app.workflows import run_leave_graph, draft_action, confirm_action
from app.web_search import search

class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.original=db.DB_PATH
        db.DB_PATH=str(Path(self.temp.name)/'company.db'); shutil.copy(DB_PATH,db.DB_PATH)
    def tearDown(self):
        db.DB_PATH=self.original; self.temp.cleanup()
    def test_leave_confirm_idempotent_and_identity_bound(self):
        payload={'leave_type':'Annual','start':'2027-01-04','end':'2027-01-05'}
        self.assertTrue(run_leave_graph('E001',**payload)['eligible'])
        token=draft_action('E001','leave',payload)
        with self.assertRaises(ValueError): confirm_action('E002',token)
        one=confirm_action('E001',token); two=confirm_action('E001',token)
        self.assertEqual(one['id'],two['id']); self.assertTrue(two['already_submitted'])
        self.assertFalse(run_leave_graph('E001',**payload)['eligible'])
    def test_past_date_rejected_and_today_allowed(self):
        with patch('app.workflows.company_today', return_value=date(2026,11,30)):
            past=run_leave_graph('E001','Casual','2026-11-24','2026-11-26')
            self.assertFalse(past['eligible'])
            self.assertIn('past', past['error'])
            with self.assertRaisesRegex(ValueError, 'past'):
                draft_action('E001','leave',{'leave_type':'Casual','start':'2026-11-24','end':'2026-11-26'})
            self.assertTrue(run_leave_graph('E001','Casual','2026-11-30','2026-11-30')['eligible'])

    def test_draft_rechecked_when_day_changes(self):
        payload={'leave_type':'Annual','start':'2027-01-04','end':'2027-01-05'}
        with patch('app.workflows.company_today', return_value=date(2027,1,4)):
            token=draft_action('E001','leave',payload)
        with patch('app.workflows.company_today', return_value=date(2027,1,5)):
            with self.assertRaisesRegex(ValueError, 'past'):
                confirm_action('E001',token)
            with db.conn() as c:
                self.assertEqual(c.execute("SELECT count(*) FROM leave_requests WHERE employee_id=? AND start_date=?",('E001','2027-01-04')).fetchone()[0],0)

    def test_ticket_requires_confirmation(self):
        token=draft_action('E001','ticket',{'title':'WiFi is broken'})
        with db.conn() as c: self.assertEqual(c.execute("select count(*) from it_tickets where title='WiFi is broken'").fetchone()[0],0)
        confirm_action('E001',token)
        with db.conn() as c: self.assertEqual(c.execute("select count(*) from it_tickets where title='WiFi is broken'").fetchone()[0],1)
    def test_web_public_query_and_source_required(self):
        class Fake:
            def create(self, **kw): return NS(choices=[NS(message=NS(content='Information https://example.org/guide'))])
        client=NS(chat=NS(completions=Fake()))
        self.assertIn('error',search('my salary details',client))
        self.assertEqual(search('general public information',client)['urls'],['https://example.org/guide'])

if __name__=='__main__': unittest.main()
