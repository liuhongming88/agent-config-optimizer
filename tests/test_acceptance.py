import json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'scripts/acceptance.py'
class AcceptanceTests(unittest.TestCase):
 def task(self,root):
  now='2026-01-01T00:00:00Z'; return {'task_id':'t1','source':{'type':'execution'},'scope':{'agent':'codex','privacy':'local'},'goal':'Codex 崩溃后自动续跑并避免重复副作用','inputs':[],'constraints':[],'workflow':[],'failures':[{'step_id':'s1','kind':'validation','summary':'状态文件损坏'}],'acceptance':[],'outcome':{'status':'partial'},'signals':{'rework_count':0,'correction_count':0,'duration_ms':0},'confidence':'observed','created_at':now,'updated_at':now}
 def test_generates_recovery_and_regression_gates(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); src=root/'task.json'; src.write_text(json.dumps(self.task(root),ensure_ascii=False),encoding='utf8'); out=root/'planned.json'
   r=subprocess.run([sys.executable,str(SCRIPT),str(src),'--output',str(out)],capture_output=True,text=True)
   self.assertEqual(r.returncode,0,r.stderr); rows=json.loads(out.read_text(encoding='utf8'))['acceptance']; text=' '.join(x['condition'] for x in rows)
   self.assertIn('中断后从首个未通过项继续',text); self.assertIn('回归验证：状态文件损坏',text); control=json.loads(out.read_text(encoding='utf8'))['execution_control']; self.assertEqual(control['stage'],'CORE'); self.assertIn('liveness',control['properties']); self.assertTrue(control['review_required'])
 def test_rejects_tampered_file_evidence(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d); task=self.task(root); p=root/'proof.txt';p.write_text('one');import hashlib
   task['acceptance']=[{'kind':'file','condition':'proof','status':'PASS','evidence':[{'kind':'file','name':'proof.txt','sha256':hashlib.sha256(b'two').hexdigest()}]}]; src=root/'task.json';src.write_text(json.dumps(task),encoding='utf8');r=subprocess.run([sys.executable,str(SCRIPT),str(src)],capture_output=True,text=True);self.assertNotEqual(r.returncode,0)
if __name__=='__main__':unittest.main()

