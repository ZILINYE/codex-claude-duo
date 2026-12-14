"""Offline tests. Synthetic CLI responses; no model usage."""
from pathlib import Path
import argparse, contextlib, io, json, os, tempfile, unittest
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
    def parse(self,*argv):
        return duo.prepare(duo.build_parser().parse_args(list(argv)))
    def test_native_install(self):
        urls,done=[],set()
        def fetch(cmd,cwd,timeout,**kw):
            urls.append(cmd[-1])
            Path(cmd[cmd.index("-o")+1]).write_text("true")
            return 0,"",""
        def run(cmd,**kw):
            self.assertEqual(kw["env"]["CODEX_NON_INTERACTIVE"],"1")
            done.add("codex" if "codex" in urls[-1] else "claude")
            return 0
        with patch.object(duo,"WIN",False),patch.object(duo,"call",side_effect=fetch),patch.object(duo.sp,"call",side_effect=run),\
             patch.object(duo.shutil,"which",side_effect=lambda n,**k:"/usr/bin/"+n),patch.object(duo,"command",side_effect=lambda n:[n] if n in done else None):
            duo.install_cli(["codex","claude"])
        self.assertEqual(urls,["https://chatgpt.com/codex/install.sh","https://claude.ai/install.sh"])
        self.assertEqual(done,{"codex","claude"})
    def test_npm_fallback(self):
        cmds=[]
        def fake(cmd,cwd,timeout,**kw):
            cmds.append(cmd)
            if "curl" in cmd[0]:raise duo.Stop("offline")
            return 0,"",""
        with patch.object(duo,"WIN",False),patch.object(duo,"call",side_effect=fake),\
             patch.object(duo.shutil,"which",side_effect=lambda n,**k:"/usr/bin/"+n),patch.object(duo,"command",side_effect=lambda n:["npm"] if n=="npm" else None):
            duo.install_cli(["claude"])
        self.assertEqual(cmds[-1][:2],["npm","install"])
        self.assertIn("@anthropic-ai/claude-code@latest",cmds[-1])
    def test_shim(self):
        b=self.r/"bin"
        with patch.object(duo,"WIN",False):
            p=duo.install_shim(b)
            self.assertIn(str(Path(duo.__file__).resolve()),p.read_text())
            self.assertTrue(os.access(p,os.X_OK))
            self.assertEqual(duo.install_shim(b),p)
            p.write_text("#!/bin/sh\necho other\n")
            self.assertIsNone(duo.install_shim(b))
            self.assertIn("other",p.read_text())
        with patch.object(duo,"WIN",True):
            self.assertIn("%*",duo.install_shim(b).read_text())
    def test_init(self):
        (self.proj/"tests").mkdir()
        (self.proj/"tests/test_a.py").write_text("")
        duo.init_project(self.proj)
        cfg=duo.read(self.proj/".duo/config.json")
        self.assertEqual(cfg["check"],["@python","-B","-m","unittest","discover","-s","tests","-v"])
        self.assertTrue((self.proj/".duo/TASK.md").is_file())
        with self.assertRaises(duo.Stop):duo.init_project(self.proj)
    def test_detect(self):
        self.assertIsNone(duo.detect(self.proj))
        (self.proj/"package.json").write_text('{"scripts":{"test":"node --test"}}')
        self.assertEqual(duo.detect(self.proj),["npm","test"])
        (self.proj/"conftest.py").write_text("")
        self.assertEqual(duo.detect(self.proj)[:4],["@python","-B","-m","pytest"])
    def test_config_run(self):
        duo.init_project(self.proj)
        cfg=duo.read(self.proj/".duo/config.json")
        cfg.update(check=["@python"],rounds=2)
        duo.save(self.proj/".duo/config.json",cfg)
        (self.proj/".duo/TASK.md").write_text("改 note",encoding="utf-8")
        args=self.parse("run",str(self.proj),"--rounds","1")
        self.assertEqual((args.rounds,args.check,args.task,args.claude_model),(1,["@python"],None,"sonnet"))
        self.assertEqual(Path(args.task_file).read_text(encoding="utf-8"),"改 note")
        duo.run_stage(args)
        self.assertEqual(duo.read(self.folder()/"receipt.json")["status"],"passed")
    def test_config_python(self):
        py=self.proj/".venv/bin/python"
        py.parent.mkdir(parents=True)
        py.write_text("")
        (self.proj/".duo").mkdir()
        duo.save(self.proj/".duo/config.json",{"check":["@python","-c","pass"],"python":".venv/bin/python"})
        args=self.parse("run",str(self.proj),"--task","x")
        self.assertEqual(args.python,str(py))
        seen=[]
        def spy(cmd,*a,**k):
            if "sandbox" in cmd:seen.append(cmd)
            return self.invoke(cmd,*a,**k)
        with patch.object(duo,"call",side_effect=spy):duo.run_stage(args)
        self.assertIn(str(py),seen[0])
    def test_config_invalid(self):
        (self.proj/".duo").mkdir()
        with self.assertRaises(duo.Stop):self.parse("run",str(self.proj))
        for bad in ({"round":3},{"rounds":True},{"only":"src"},{"effort":"max"}):
            duo.save(self.proj/".duo/config.json",bad)
            with self.assertRaises(duo.Stop):self.parse("run",str(self.proj),"--task","x")
    def test_last(self):
        self.assertEqual(duo.build_parser().parse_args(["apply"]).id,"last")
        self.runone()
        first=self.folder()
        self.assertEqual(duo.find_run("last"),first)
        duo.apply(duo.find_run("last"))
        self.assertEqual(self.old.read_bytes(),b"updated1")
        out=io.StringIO()
        with contextlib.redirect_stdout(out):duo.show_runs()
        self.assertIn(first.name,out.getvalue())
        self.assertIn(str(self.proj),out.getvalue())
        self.assertIn("已写回",out.getvalue())
        later=self.r/"state/runs/29991231-235959-00000000"
        later.mkdir()
        self.assertEqual(duo.find_run("last"),later)
        with self.assertRaises(duo.Stop):duo.apply(later)
        with self.assertRaises(duo.Stop):duo.find_run("../x")
if __name__=="__main__":unittest.main()
