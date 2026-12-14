"""Offline tests. Synthetic CLI responses; no model usage."""
from pathlib import Path
import argparse, contextlib, io, json, os, sys, tempfile, time, unittest
from unittest.mock import patch
import duo
REAL_CALL=duo.call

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
        if kw.get("on_line"):
            kw["on_line"](json.dumps({"type":"item.completed","item":{"type":"file_change","changes":[{"path":str(cwd/"note.md"),"kind":"update"}]}}))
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
    def test_call_streams(self):
        seen=[]
        code="import sys,time\nprint(sys.stdin.read().strip(),flush=True)\ntime.sleep(0.4)\nprint('b',flush=True)"
        t0=time.time()
        rc,out,_=REAL_CALL([sys.executable,"-c",code],self.r,20,prompt="a",on_line=lambda l:seen.append((l,time.time()-t0)))
        self.assertEqual((rc,out.split()),(0,["a","b"]))
        self.assertEqual([l for l,_ in seen],["a","b"])
        self.assertGreater(seen[1][1]-seen[0][1],0.3)
    def test_call_limits(self):
        t0=time.time()
        with self.assertRaises(duo.Stop):REAL_CALL([sys.executable,"-c","import time;time.sleep(30)"],self.r,0.5)
        self.assertLess(time.time()-t0,10)
        with patch.object(duo,"OUTPUT_CAP",1000),self.assertRaises(duo.Stop):
            REAL_CALL([sys.executable,"-c","print('x'*5000)"],self.r,20)
        self.assertEqual(REAL_CALL([sys.executable,"-c","print('a')"],self.r,20,on_line=lambda l:1/0)[0],0)
    def monitor(self):
        run=self.r/"run"
        run.mkdir()
        m=duo.Monitor(run,"id1",self.proj,3)
        m.round=1
        return run,m
    def events(self,run):
        return [json.loads(l) for l in (run/"events.jsonl").read_text(encoding="utf-8").splitlines()]
    def test_monitor_codex(self):
        run,m=self.monitor()
        cmd="bash -lc 'pytest -q'"
        for e in [{"type":"thread.started","thread_id":"x"},{"type":"turn.started"},
                  {"type":"item.started","item":{"id":"1","type":"command_execution","command":cmd,"status":"in_progress"}},
                  {"type":"item.completed","item":{"id":"1","type":"command_execution","command":cmd,"exit_code":0,"status":"completed"}},
                  {"type":"item.completed","item":{"id":"2","type":"file_change","changes":[{"path":str(run/"work/src/a.py"),"kind":"update"},{"path":"b.py","kind":"add"}]}},
                  {"type":"item.completed","item":{"id":"3","type":"agent_message","text":"done sk-"+"a"*30}},
                  {"type":"turn.completed","usage":{"input_tokens":100,"cached_input_tokens":40,"output_tokens":7}}]:
            m.codex(json.dumps(e),cwd=run/"work")
        m.codex("not json")
        ev=self.events(run)
        self.assertEqual([e["kind"] for e in ev],["start","command","edit","message","usage"])
        self.assertTrue(all(e["agent"]=="codex" and e["round"]==1 for e in ev))
        self.assertIn("pytest",ev[1]["summary"])
        self.assertIn("src/a.py",ev[2]["summary"])
        self.assertNotIn(str(run),ev[2]["summary"])
        self.assertNotIn("sk-a",(run/"events.jsonl").read_text(encoding="utf-8"))
        st=duo.read(run/"status.json")
        self.assertEqual(st["tokens"]["codex"],{"input":100,"cached":40,"output":7})
        self.assertEqual((st["id"],st["round"],st["rounds"]),("id1",1,3))
    def test_claude_stream(self):
        lines=[{"type":"system","subtype":"init","model":"sonnet"},
               {"type":"assistant","message":{"content":[{"type":"text","text":"thinking"}]}},
               {"type":"result","subtype":"success","is_error":False,"structured_output":{"status":"approved","findings":[],"notes":["ok"]},
                "usage":{"input_tokens":50,"output_tokens":9,"cache_read_input_tokens":5},"total_cost_usd":0.012}]
        raw="\n".join(json.dumps(x) for x in lines)
        self.assertEqual(duo.verdict(raw)["status"],"approved")
        run,m=self.monitor()
        for l in raw.splitlines():m.claude(l)
        self.assertEqual(duo.read(run/"status.json")["tokens"]["claude"],{"input":50,"output":9,"cache_read":5,"cost_usd":0.012})
        self.assertEqual([e["kind"] for e in self.events(run)],["start","usage"])
    def test_status_flow(self):
        self.runone()
        f=self.folder()
        st=duo.read(f/"status.json")
        self.assertEqual((st["state"],st["phase"]),("passed","done"))
        ev=self.events(f)
        phases=[e["summary"] for e in ev if e["kind"]=="phase"]
        for word in ("实现","验收","审查","复测"):
            self.assertTrue(any(word in p for p in phases),word)
        self.assertIn("edit",[e["kind"] for e in ev])
        self.assertIn("usage",duo.read(f/"receipt.json"))
    def test_status_failed(self):
        self.answers=["maybe"]
        with self.assertRaises(duo.Stop):self.runone()
        st=duo.read(self.folder()/"status.json")
        self.assertEqual(st["state"],"failed")
        self.assertTrue(st["reason"])
    def test_paint(self):
        with patch.dict(os.environ,{},clear=False):
            os.environ.pop("NO_COLOR",None)
            self.assertIn("\x1b[",duo.paint("x","green",tty=True))
            self.assertEqual(duo.paint("x","green",tty=False),"x")
            os.environ["NO_COLOR"]="1"
            self.assertEqual(duo.paint("x","green",tty=True),"x")
        lines=duo.box(["运行 ID  abc","result ok"]).splitlines()
        self.assertEqual(len({duo.width(l) for l in lines}),1)
    def test_runs_live(self):
        run=self.r/"state/runs/20261214-120000-aaaaaaaa"
        run.mkdir(parents=True)
        duo.save(run/"meta.json",{"project":str(self.proj)})
        for pid,word in ((os.getpid(),"运行中"),(2**22+12345,"已中断")):
            duo.save(run/"status.json",{"state":"running","phase":"review","round":2,"rounds":3,"pid":pid})
            out=io.StringIO()
            with contextlib.redirect_stdout(out):duo.show_runs()
            self.assertIn(word,out.getvalue())
    def test_validate_config(self):
        cfg={"check":[".venv/bin/python","-m","pytest"],"python":".venv/bin/python","rounds":2}
        duo.validate_config(self.proj,cfg)
        self.assertEqual(cfg["python"],".venv/bin/python")
        with self.assertRaises(duo.Stop):duo.validate_config(self.proj,{"rounds":9})
        with self.assertRaises(duo.Stop):duo.validate_config(self.proj,{"timeout":0})
    def test_run_summary(self):
        self.runone()
        info=duo.run_summary(self.folder())
        self.assertEqual((info["state"],info["project"],info["round"],info["files"]),("通过，待写回",str(self.proj),1,["new.txt","note.md"]))
        self.assertIn("codex",info["tokens"])
    def test_gui_args(self):
        import duo_gui
        for args in (["@python","-B","-m","unittest","discover","-s","tests"],[r"C:\Program Files\py.exe","-c","print('a b')"],[]):
            self.assertEqual(duo_gui.split_args(duo_gui.join_args(args)),args)
        self.assertEqual(duo_gui.split_args('node --test "tests/a b.js"'),["node","--test","tests/a b.js"])
    def test_gui_form(self):
        import duo_gui
        form=duo_gui.config_to_form({"only":["src","tests"],"check":["@python","-m","pytest"],"rounds":2})
        self.assertEqual((form["only"],form["mode"],form["check"],form["rounds"],form["effort"]),("src\ntests","test","@python -m pytest",2,"high"))
        form.update(mode="review",python="  ",codex_model="",exclude="data\n\n cache ")
        cfg=duo_gui.form_to_config(form)
        self.assertEqual((cfg["check"],cfg["review_only"],cfg["python"],cfg["codex_model"],cfg["exclude"]),(None,True,None,None,["data","cache"]))
        duo.validate_config(self.proj,cfg)
        self.assertNotIn("apply",cfg)
    def test_gui_run_files(self):
        import duo_gui
        self.runone()
        f=self.folder()
        lines=duo_gui.latest_diff(f)
        self.assertIn(("+updated1","add"),[(t.rstrip("\n"),tag) for t,tag in lines])
        self.assertTrue(any(tag=="head" for _,tag in lines))
        tail=duo_gui.Tail(f/"events.jsonl")
        first=tail.read()
        self.assertTrue(first and all("kind" in e for e in first))
        self.assertEqual(tail.read(),[])
        with open(f/"events.jsonl","a",encoding="utf-8") as fh:
            fh.write(json.dumps({"agent":"duo","kind":"x","summary":"y"})+"\n")
        self.assertEqual([e["kind"] for e in tail.read()],["x"])
        argv=duo_gui.run_argv(self.proj,apply=True)
        self.assertEqual(argv[-3:],["run",str(self.proj),"--apply"])
        self.assertEqual(duo.build_parser().parse_args(["gui"]).action,"gui")
    def test_shortcut(self):
        exe=self.r/"py/python.exe"
        exe.parent.mkdir()
        exe.write_text("")
        (exe.parent/"pythonw.exe").write_text("")
        seen=[]
        with patch.object(duo,"WIN",True),patch.dict(os.environ,{"APPDATA":str(self.r/"ad")}),patch.object(duo.sys,"executable",str(exe)),\
             patch.object(duo.shutil,"which",return_value="powershell.exe"),patch.object(duo.sp,"run",side_effect=lambda cmd,**k:seen.append(cmd) or argparse.Namespace(returncode=0)):
            lnk=duo.install_shortcut()
        self.assertEqual(lnk.name,"Duo.lnk")
        script=seen[0][-1]
        for part in (str(lnk),str(exe.parent/"pythonw.exe"),"duo_gui.py"):
            self.assertIn(part,script)
        with patch.object(duo,"WIN",False):
            self.assertIsNone(duo.install_shortcut())
if __name__=="__main__":unittest.main()
