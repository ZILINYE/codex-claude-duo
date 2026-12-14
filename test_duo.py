"""Offline tests. Synthetic CLI responses; no model usage."""
from pathlib import Path
import argparse, contextlib, io, json, tempfile, unittest
from unittest.mock import patch
import duo

class TestDuo(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r=Path(tmp.name).resolve()
        self.proj=self.r/"有 空格"
        self.proj.mkdir()
        self.old=self.proj/"note.md"
        self.old.write_bytes(b"original")
        self.answers=["approved"]
        self.rounds=0
        self.results=[0,0]
        self.args=argparse.Namespace(action="run",project=self.proj,task="write",task_file=None,check=["@python"],
            review_only=False,apply=False,codex_model=None,claude_model="sonnet",only=[],exclude=[],
            effort="high",timeout=30,test_timeout=30,rounds=3)
        self.stack=contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for ctx in (patch.object(duo,"ROOT",self.r/"state"),patch.object(duo,"ready",return_value=(["codex"],["claude"])),
                    patch.object(duo,"call",side_effect=self.invoke),contextlib.redirect_stdout(io.StringIO())):
            self.stack.enter_context(ctx)
    def invoke(self,cmd,cwd,timeout,prompt=None,logfile=None,**kw):
        if cmd[0]=="claude":
            assert "--tools" in cmd and cmd[cmd.index("--tools")+1]==""
            assert "original" in prompt
            a=self.answers.pop(0)
            if a=="error":raise duo.Stop("interrupted")
            return 0,json.dumps({"structured_output":{"status":a,"notes":[],"findings":[] if a=="approved" else ["fix"]}}),""
        if "sandbox" in cmd:
            (cwd/"temp").write_text("build")
            return self.results.pop(0),"","test output"
        self.rounds+=1
        (cwd/"note.md").write_text("updated"+str(self.rounds))
        (cwd/"new.txt").write_text("new")
        return 0,"",""
    def runone(self):
        duo.run_stage(self.args)
    def folder(self):
        return next((self.r/"state/runs").iterdir())
    def test_happy(self):
        self.runone()
        self.assertEqual(self.old.read_bytes(),b"original")
        duo.apply(self.folder())
        self.assertEqual(self.old.read_bytes(),b"updated1")
        self.assertTrue((self.proj/"new.txt").is_file())
        self.assertFalse((self.proj/"temp").exists())
        with self.assertRaises(duo.Stop):duo.apply(self.folder())
    def test_feedback(self):
        self.results=[1,0,0,0]
        self.answers=["changes_requested","approved"]
        self.args.apply=True
        self.runone()
        self.assertEqual(self.old.read_text(),"updated3")
    def test_resume(self):
        self.answers=["error","approved"]
        self.results=[0,0,0]
        self.args.apply=True
        with self.assertRaises(duo.Stop):self.runone()
        f=self.folder()
        cfg=duo.read(f/"pending.json")["args"]
        self.assertFalse(cfg["apply"])
        duo.run_stage(argparse.Namespace(**cfg,resume_id=f.name))
        self.assertEqual(self.rounds,1)
        self.assertEqual(self.old.read_text(),"original")
        self.assertTrue((f/"receipt.json").is_file())
    def test_bad_review(self):
        self.answers=["maybe"]
        with self.assertRaises(duo.Stop):self.runone()
        self.assertFalse((self.folder()/"receipt.json").exists())
    def test_fail_final(self):
        self.args.apply=True
        self.results=[0,1]
        with self.assertRaises(duo.Stop):self.runone()
        self.assertEqual(self.old.read_text(),"original")
    def test_conflict(self):
        self.runone()
        self.old.write_text("user edit")
        with self.assertRaises(duo.Stop):duo.apply(self.folder())
        self.assertEqual(self.old.read_text(),"user edit")
    def test_tamper(self):
        self.runone()
        (self.folder()/"work/note.md").write_text("unsafe")
        with self.assertRaises(duo.Stop):duo.apply(self.folder())
    def test_scope(self):
        self.args.only=["note.md"]
        with self.assertRaises(duo.Stop):self.runone()
    def test_limit(self):
        self.results=[1,1,1]
        with self.assertRaises(duo.Stop):self.runone()
        self.assertEqual(self.rounds,3)
        self.assertEqual(self.answers,["approved"])
    def test_omit(self):
        (self.proj/".env.development").write_text("key")
        (self.proj/"credentials.json").write_text("secret")
        self.runone()
        self.assertEqual(sorted(duo.files(self.folder()/"base")),["note.md"])
    def test_review_alone(self):
        self.args.check=None
        self.args.review_only=True
        self.runone()
        self.assertEqual(duo.read(self.folder()/"receipt.json")["status"],"reviewed_only")
    def test_win_shim(self):
        p=self.r/"node_modules/.bin/codex.cmd"
        pkg=self.r/"node_modules/@openai/codex"
        pkg.mkdir(parents=True)
        (pkg/"package.json").write_text('{"bin":{"codex":"main.js"}}')
        (pkg/"main.js").touch()
        with patch.object(duo,"WIN",True), patch.object(duo.shutil,"which",side_effect=[str(p),"node.exe"]):
            self.assertEqual(duo.command("codex"),["node.exe",str(pkg/"main.js")])
if __name__=="__main__":unittest.main()
