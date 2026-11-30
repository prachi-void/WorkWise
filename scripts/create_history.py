"""Create synthetic 2022–2026 policy histories and SQLite metadata without resetting HR data."""
import json, re, glob, os
from app.config import POLICY_DIR, DATA_DIR
from app.db import conn
from datetime import datetime,timezone

def build():
    records=[]
    for path in sorted(glob.glob(os.path.join(POLICY_DIR,'*.md'))):
        with open(path,encoding='utf8') as f: text=f.read()
        name=os.path.basename(path).replace('.md','')
        doc=text.splitlines()[0].lstrip('# ').strip()
        for year in range(2022,2027):
            content=text
            if name=='leave_policy' and year<2026:
                annual={2022:14,2023:15,2024:16,2025:17}[year]
                carry={2022:5,2023:6,2024:7,2025:8}[year]
                content=content.replace('18 days of annual leave',f'{annual} days of annual leave').replace('Up to 10 unused days',f'Up to {carry} unused days')
            if name=='expense_policy' and year<2026:
                limit={2022:15,2023:20,2024:20,2025:25}[year]
                content=content.replace('within 30 days of the expense date',f'within {limit} days of the expense date').replace('Claims older than 30 days',f'Claims older than {limit} days')
            if name=='travel_policy' and year<2026:
                price={2022:'5,000',2023:'6,000',2024:'6,500',2025:'7,000'}[year]
                content=content.replace('INR 8,000 in metro cities',f'INR {price} in metro cities')
            if name=='remote_work_policy' and year<2026:
                days={2022:10,2023:12,2024:15,2025:18}[year]
                content=content.replace('up to 20 days per year',f'up to {days} days per year')
            if name=='it_security_policy' and year<2026:
                length={2022:8,2023:10,2024:12,2025:12}[year]
                content=content.replace('at least 14 characters',f'at least {length} characters')
            if name=='code_of_conduct' and year<2026:
                limit={2022:'500',2023:'1,000',2024:'1,500',2025:'1,500'}[year]
                content=content.replace('more than INR 2,000',f'more than INR {limit}')
            if name=='holiday_calendar':
                content=re.sub(r'Company Holiday Calendar 2027',f'Company Holiday Calendar {year}',content)
                doc=f'Company Holiday Calendar {year}'
            sections=re.split(r'\n(?=## )',content)[1:]
            for i,section in enumerate(sections):
                records.append({'id':f'{name}:{year}:{i}','policy_id':name,'doc':doc,'version':str(year),'effective_from':f'{year}-01-01','effective_to':f'{year}-12-31','updated':f'{year}-01-01','section':section.splitlines()[0].lstrip('# ').strip(),'text':section.strip(),'synthetic':True})
    out=os.path.join(DATA_DIR,'policy_history.json')
    with open(out,'w',encoding='utf8') as f: json.dump(records,f,indent=2)
    sync_database(records)
    print(f'Generated {len(records)} synthetic sections in {len(set((r["policy_id"],r["version"]) for r in records))} versions; existing employee data kept.')

def sync_database(records):
    with conn() as c:
        c.execute('CREATE TABLE IF NOT EXISTS policy_versions (id TEXT PRIMARY KEY, policy_id TEXT, title TEXT, version TEXT, effective_from TEXT, effective_to TEXT, synthetic INTEGER)')
        c.execute('CREATE TABLE IF NOT EXISTS policy_sections (id TEXT PRIMARY KEY, version_id TEXT, section TEXT, content TEXT, FOREIGN KEY(version_id) REFERENCES policy_versions(id))')
        for r in records:
            vid=r['policy_id']+':'+r['version']
            c.execute('INSERT OR REPLACE INTO policy_versions VALUES (?,?,?,?,?,?,?)',(vid,r['policy_id'],r['doc'],r['version'],r['effective_from'],r['effective_to'],1))
            c.execute('INSERT OR REPLACE INTO policy_sections VALUES (?,?,?,?)',(r['id'],vid,r['section'],r['text']))
if __name__=='__main__':build()
