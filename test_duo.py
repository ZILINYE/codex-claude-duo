"""Offline tests. Synthetic CLI responses; no model usage."""
from pathlib import Path
import argparse, contextlib, io, json, os, re, sys, tempfile, time, unittest
from unittest.mock import patch
import duo
REAL_CALL=duo.call
REAL_READY=duo.ready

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
    def api(self,*args,data=None,code=0):
        out,err=io.StringIO(),io.StringIO()
        raw=data if isinstance(data,str) else json.dumps(data,ensure_ascii=False)
        with patch.object(sys,"argv",["duo","api",*map(str,args)]),patch.object(sys,"stdin",io.StringIO(raw)),\
             patch.object(os,"umask"),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            if code:
                with self.assertRaises(SystemExit) as ex:duo.main()
                self.assertEqual(ex.exception.code,code)
            else:
                duo.main()
        self.assertEqual(err.getvalue(),"")
        self.assertEqual(len(out.getvalue().splitlines()),1)
        result=json.loads(out.getvalue())
        if code:
            self.assertEqual(set(result),{"error"})
            self.assertTrue(result["error"])
        return result
    def test_api_version(self):
        self.assertEqual(self.api("version"),{"api":1,"version":duo.__version__,"frozen":False})
        self.api("runs","--limit","bad",code=2)
        self.api("config-get",code=2)
        with patch.object(sys,"version_info",(3,9)):
            self.assertIn("3.10",self.api("version",code=2)["error"])
    def test_api_config_roundtrip(self):
        d=self.proj/".duo"
        before=self.api("config-get",self.proj)
        self.assertEqual(before,dict(project=str(self.proj),initialized=False,
                                     config=dict(duo.DEFAULTS,task_file="TASK.md"),task="",memory=""))
        self.assertFalse(d.exists())
        self.assertEqual(self.api("config-set",self.proj,data=dict(config=before["config"],task="第一行\r\n第二行")),
                         {"ok":True})
        self.assertEqual((d/"TASK.md").read_bytes(),"第一行\n第二行".encode())
        after=self.api("config-get",self.proj)
        self.assertEqual(after,dict(before,initialized=True,task="第一行\n第二行"))
        self.api("config-set",self.proj,data=dict(config=after["config"],task=""))
        self.assertEqual(self.api("config-get",self.proj),after)
    def test_api_config_paths(self):
        cfg=dict(python=".venv/bin/python",check=["tools/check","arg"],task_file="tasks/目标.md")
        original=json.dumps(cfg)
        duo.validate_config(self.proj,cfg)
        self.assertEqual(json.dumps(cfg),original)
        self.api("config-set",self.proj,data=dict(config=cfg,task="说明"))
        result=self.api("config-get",self.proj)
        self.assertEqual(result["config"],dict(duo.DEFAULTS,**cfg))
        self.assertEqual(result["task"],"说明")
        self.api("config-set",self.proj,data=dict(config=result["config"],task=result["task"]))
        self.assertEqual(duo.read(self.proj/".duo/config.json"),result["config"])
        self.assertEqual(duo.load_config(self.proj)["check"],[str(self.proj/"tools/check"),"arg"])
        for name in ("missing.md","../note.md",str(self.old)):
            duo.save(self.proj/".duo/config.json",dict(task_file=name))
            result=self.api("config-get",self.proj)
            self.assertEqual((result["task"],result["config"]["task_file"]),("",name))
        self.api("config-set",self.proj,data=dict(config={"task_file":"../note.md"},task="x"),code=2)
        self.assertEqual(self.old.read_bytes(),b"original")
    def test_api_config_invalid(self):
        for data in ("{",[],{},{"config":[]},{"config":{},"task":42},{"config":{"rounds":True}},
                     {"config":{"check":[""]}},{"config":{"unknown":"x"}}):
            self.api("config-set",self.proj,data=data,code=2)
        self.assertFalse((self.proj/".duo").exists())
        duo.ROOT.mkdir()
        self.api("config-set",duo.ROOT,data={"config":{}},code=2)
        self.assertFalse((duo.ROOT/".duo").exists())
        (self.proj/".duo").mkdir()
        duo.save(self.proj/".duo/config.json",{"effort":"max"})
        self.api("config-get",self.proj,code=2)
    def test_api_runs(self):
        self.assertEqual(self.api("runs"),[])
        ids=[]
        for i,project in enumerate((str(self.proj),str(self.proj),str(self.r),42)):
            run=duo.ROOT/"runs"/f"20261214-12000{i}-aaaaaaaa"
            run.mkdir(parents=True)
            ids.append(run.name)
            duo.save(run/"meta.json",{"project":project})
        self.assertEqual([r["id"] for r in self.api("runs")],ids[::-1])
        self.assertEqual(self.api("runs","--limit","0"),[])
        rows=self.api("runs","--project",self.proj,"--limit","1")
        self.assertEqual([r["id"] for r in rows],[ids[1]])
        run=duo.ROOT/"runs"/ids[1]
        duo.save(run/"status.json",dict(state="running",phase="review",round=2,rounds=3,pid=os.getpid()))
        state=self.api("runs","--project",self.proj)[0]["state"]
        self.assertEqual(state,"运行中 · 审查 2/3")
        out=io.StringIO()
        with contextlib.redirect_stdout(out):duo.show_runs()
        self.assertIn(state,out.getvalue())
    def test_api_run_detail(self):
        run=duo.ROOT/"runs/20261214-120000-bbbbbbbb"
        for key in ("last",run.name,"../x"):
            self.api("run-detail",key,code=2)
        run.mkdir(parents=True)
        tokens={"codex":{"input":10}}
        duo.save(run/"status.json",dict(round=2,rounds=3,tokens=tokens))
        duo.save(run/"1-review.json",{"status":"changes_requested"})
        duo.save(run/"1-diff.json",[{"path":"old"}])
        detail=self.api("run-detail","last")
        self.assertEqual((detail["review"],detail["diff"]),(None,[]))
        review={"status":"approved","notes":["通过"],"findings":[]}
        delta=[{"path":"note.md","new":False,"diff":["+new\n"]}]
        duo.save(run/"2-review.json",review)
        duo.save(run/"2-diff.json",delta)
        duo.save(run/"receipt.json",dict(status="passed",project=str(self.proj),files=["note.md"],round=2))
        summary=dict(id=run.name,state="通过，待写回",project=str(self.proj),round=2,rounds=3,
                     tokens=tokens,files=["note.md"])
        self.assertEqual(self.api("runs"),[summary])
        self.assertEqual(self.api("run-detail",run.name),dict(summary,review=review,diff=delta))
        duo.save(run/"applied.json",["note.md"])
        self.assertEqual(self.api("run-detail","last")["state"],"已写回")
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
        with patch.dict(os.environ,{"TERM":"xterm-256color"},clear=False):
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
    def test_codex_overrides(self):
        home=self.r/"codexhome"
        home.mkdir()
        cfg=home/"config.toml"
        def get(text,env=None):
            cfg.write_text(text,encoding="utf-8")
            with patch.object(duo,"WIN",True),patch.dict(os.environ,{"CODEX_HOME":str(home),**(env or {})}):
                os.environ.pop("DUO_CODEX_WINDOWS_SANDBOX",None) if not env else None
                return duo.codex_overrides()
        self.assertEqual(get('model = "x"\n[windows]\nsandbox = "elevated" # note\n'),["-c",'windows.sandbox="elevated"'])
        self.assertEqual(get('windows.sandbox = "unelevated"\n'),["-c",'windows.sandbox="unelevated"'])
        self.assertEqual(get('[features]\nprefer_mxc = true\n'),["-c","features.prefer_mxc=true"])
        self.assertEqual(get(''),["-c",'windows.sandbox="unelevated"'])
        self.assertEqual(get('[windows]\nsandbox = "elevated"\n',{"DUO_CODEX_WINDOWS_SANDBOX":"mxc"}),["-c",'windows.sandbox="mxc"'])
        self.assertEqual(get('[windows]\nsandbox = "bad value; rm"\n'),["-c",'windows.sandbox="unelevated"'])
        with patch.object(duo,"WIN",False):
            self.assertEqual(duo.codex_overrides(),[])
    def test_overrides_used(self):
        seen=[]
        def spy(cmd,*a,**k):
            seen.append(cmd)
            return self.invoke(cmd,*a,**k)
        with patch.object(duo,"codex_overrides",return_value=["-c","MARK=1"]),patch.object(duo,"call",side_effect=spy):
            self.runone()
        codex_cmds=[c for c in seen if c[0]=="codex"]
        self.assertTrue(codex_cmds)
        for c in codex_cmds:
            self.assertIn("MARK=1",c)
            self.assertLess(c.index("MARK=1"),c.index("--") if "--" in c else len(c))
    def test_live_windows(self):
        import types
        alive={4242}
        fake=types.SimpleNamespace(SYNCHRONIZE=0x100000,WAIT_TIMEOUT=0x102,closed=[],
            OpenProcess=lambda access,inherit,pid:pid if pid in alive else (_ for _ in ()).throw(OSError(87,"bad pid")),
            WaitForSingleObject=lambda h,ms:0x102,CloseHandle=lambda h:fake.closed.append(h))
        with patch.object(duo,"WIN",True),patch.dict(duo.sys.modules,{"_winapi":fake}),\
             patch.object(duo.os,"kill",side_effect=AssertionError("os.kill must not run on Windows")):
            self.assertTrue(duo.live({"state":"running","pid":4242}))
            self.assertFalse(duo.live({"state":"running","pid":999}))
            self.assertFalse(duo.live({"state":"running","pid":2**40}))
            self.assertFalse(duo.live({"state":"running","pid":True}))
            fake.WaitForSingleObject=lambda h,ms:0
            self.assertFalse(duo.live({"state":"running","pid":4242}))
        self.assertEqual(fake.closed,[4242,4242])

    def freeze(self):
        self.stack.enter_context(patch.object(duo,"FROZEN",True))
        self.stack.enter_context(patch.object(sys,"executable",str(self.r/"Duo App/duo-core.exe")))

    def test_frozen_shims(self):
        self.freeze()
        with patch.object(duo,"WIN",False),patch.object(sys,"executable","/opt/Duo App/duo-core"):
            p=duo.install_shim(self.r)
            self.assertEqual(p.name,"duo")
            self.assertEqual(p.read_text(encoding="utf-8").splitlines()[-1],'exec "/opt/Duo App/duo-core" "$@"')
        with patch.object(duo,"WIN",True):
            p=duo.install_shim(self.r)
            self.assertEqual(p.name,"duo.cmd")
            self.assertEqual(p.read_text(encoding="utf-8").splitlines()[-1],f'"{sys.executable}" %*')

    def test_python_interpreter(self):
        configured=str(self.proj/".venv/bin/python")
        with patch.object(duo.shutil,"which") as which:
            self.assertEqual(duo.python_interpreter(),[sys.executable])
            self.assertEqual(duo.python_interpreter(configured),[configured])
            self.freeze()
            self.assertEqual(duo.python_interpreter(configured),[configured])
            which.assert_not_called()
        with patch.object(duo,"WIN",True):
            choices={"python3":"first","python":"second","py":"launcher"}
            with patch.object(duo.shutil,"which",side_effect=choices.get):
                self.assertEqual(duo.python_interpreter(),["first"])
                choices.pop("python3")
                self.assertEqual(duo.python_interpreter(),["second"])
                choices.pop("python")
                self.assertEqual(duo.python_interpreter(),["py","-3"])
                with patch.object(duo,"WIN",False),self.assertRaisesRegex(duo.Stop,"python"):
                    duo.python_interpreter()
                choices.clear()
                with self.assertRaisesRegex(duo.Stop,"config.json.*python"):
                    duo.python_interpreter()

    def test_frozen_run_and_demo(self):
        self.freeze()
        with patch.object(duo,"WIN",True),patch.object(duo.shutil,"which",side_effect={"py":"py.exe"}.get),\
             patch.object(duo,"stage") as stage:
            self.args.check=["@python","-B","test_duo.py"]
            self.runone()
            self.assertEqual(stage.call_args.args[5],["py","-3","-B","test_duo.py"])
            duo.run_stage(self.parse("demo",str(self.r/"demo")))
            self.assertEqual(stage.call_args.args[5][:5],["py","-3","-I","-B","-c"])

    def test_frozen_sandbox(self):
        self.freeze()
        duo.ROOT.mkdir()
        output=json.dumps(self.api("version"))
        def respond(cmd,*args,**kw):
            if "sandbox" in cmd:
                self.assertEqual(cmd[cmd.index("--")+1:],[sys.executable,"api","version"])
                self.assertTrue(kw["test"])
                return 0,output,output
            if "--help" in cmd:
                return 0,"","--ephemeral --ignore-user-config --sandbox --json --safe-mode --json-schema --effort --strict-mcp-config --tools --verbose stream-json"
            return 0,'{"loggedIn":true,"authMethod":"claude.ai"}',"ChatGPT"
        with patch.object(duo,"command",side_effect=lambda name:[name]),patch.object(duo,"call",side_effect=respond),\
             patch.object(duo,"codex_overrides",return_value=[]):
            REAL_READY()
            output="duo-ok"
            with self.assertRaisesRegex(duo.Stop,"沙盒自检失败"):
                REAL_READY()

    def test_frozen_init(self):
        self.freeze()
        expected=Path(__file__).with_name("TASK.md").read_text(encoding="utf-8")
        self.assertEqual(duo.TASK_TEMPLATE,expected)
        with patch.object(duo,"__file__",str(self.r/"duo.py")):
            duo.init_project(self.proj)
            self.assertEqual((self.proj/".duo/TASK.md").read_text(encoding="utf-8"),expected)
            (self.r/"TASK.md").write_text("自定义模板",encoding="utf-8")
            other=self.r/"other"
            other.mkdir()
            duo.init_project(other)
            self.assertEqual((other/".duo/TASK.md").read_text(encoding="utf-8"),"自定义模板")

    def test_frozen_version(self):
        self.freeze()
        out=io.StringIO()
        with patch.object(sys,"argv",["duo","--version"]),patch.object(os,"umask"),\
             contextlib.redirect_stdout(out),self.assertRaises(SystemExit) as ex:
            duo.main()
        self.assertEqual(ex.exception.code,0)
        self.assertEqual(out.getvalue().strip(),duo.__version__)
        self.assertEqual(self.api("version"),{"api":1,"version":duo.__version__,"frozen":True})
        self.assertFalse(duo.ROOT.exists())

    def test_api_status(self):
        run=duo.ROOT/"runs/20261214-120000-aaaaaaaa"
        run.mkdir(parents=True)
        duo.save(run/"meta.json",{"project":str(self.proj)})
        self.assertEqual(self.api("status",run.name),dict(duo.run_summary(run),status=None))
        status=dict(state="failed",round=2,rounds=4,reason="审查中断",extra={"key":[1,2]})
        duo.save(run/"status.json",status)
        self.assertEqual(self.api("status","last"),dict(duo.run_summary(run),status=status))

    def test_api_status_errors(self):
        run=duo.ROOT/"runs/20261214-120000-aaaaaaaa"
        for key in ("last",run.name,"../x"):
            self.api("status",key,code=2)
        run.mkdir(parents=True)
        (run/"status.json").write_text("{",encoding="utf-8")
        self.api("status",run.name,code=2)

    def test_api_events(self):
        run=duo.ROOT/"runs/20261214-120000-aaaaaaaa"
        run.mkdir(parents=True)
        self.assertEqual(self.api("events","last"),{"events":[],"next":0})
        path=run/"events.jsonl"
        path.write_text('{"kind":"开始"}\n{\n\nNaN\n{"kind":"完成"}\nbad',encoding="utf-8")
        first,last={"kind":"开始"},{"kind":"完成"}
        self.assertEqual(self.api("events",run.name),{"events":[first,last],"next":6})
        self.assertEqual(self.api("events","last","--after",4),{"events":[last],"next":6})
        for n in (6,10):
            self.assertEqual(self.api("events","last","--after",n),{"events":[],"next":6})

    def test_api_events_errors(self):
        run=duo.ROOT/"runs/20261214-120000-aaaaaaaa"
        for key in ("last",run.name,"../x"):
            self.api("events",key,code=2)
        run.mkdir(parents=True)
        for n in (-1,"abc"):
            self.api("events","last","--after",n,code=2)

    @contextlib.contextmanager
    def mock_checks(self,sandbox_output="duo-ok",signed_in=True):
        def respond(cmd,*args,**kw):
            if "sandbox" in cmd:
                return 0,sandbox_output,sandbox_output
            if "--version" in cmd:
                return 0,"1.0",""
            if "--help" in cmd:
                return 0,"","--ephemeral --ignore-user-config --sandbox --json --safe-mode --json-schema --effort --strict-mcp-config --tools --verbose stream-json"
            if not signed_in:
                return 1,"",""
            return 0,'{"loggedIn":true,"authMethod":"claude.ai"}',"ChatGPT"
        with (patch.dict(os.environ),patch.object(duo,"WIN",False),
              patch.object(duo,"command",side_effect=lambda name:[name]),
              patch.object(duo,"ready",REAL_READY),patch.object(duo,"call",side_effect=respond) as calls):
            yield calls

    def test_api_doctor(self):
        lines=["codex 1.0","claude 1.0","codex 订阅登录已确认","claude 订阅登录已确认",
               "独立验收沙盒可用","环境就绪。状态目录 "+str(duo.ROOT)]
        with self.mock_checks() as calls:
            self.assertEqual(self.api("doctor"),dict(ok=True,lines=lines,error=None))
            self.assertIn("sandbox",calls.call_args.args[0])

    def test_api_doctor_errors(self):
        with self.mock_checks(),patch.object(duo,"command",return_value=None),patch.object(duo,"install_cli") as install:
            result=self.api("doctor")
            self.assertFalse(result["ok"])
            self.assertEqual(result["lines"],[])
            self.assertIn("缺少",result["error"])
            install.assert_not_called()
        with self.mock_checks(signed_in=False),patch.object(duo.sp,"call") as login:
            result=self.api("doctor")
            self.assertFalse(result["ok"])
            self.assertEqual(result["lines"],["codex 1.0","claude 1.0"])
            self.assertIn("未确认订阅登录",result["error"])
            login.assert_not_called()

    def test_api_init(self):
        (self.proj/"pytest.ini").touch()
        check=["@python","-B","-m","pytest","-q"]
        self.assertEqual(self.api("init",self.proj),{"ok":True,"check":check})
        self.assertEqual(duo.read(self.proj/".duo/config.json")["check"],check)
        self.assertTrue((self.proj/".duo/TASK.md").is_file())
        other=self.r/"other"
        other.mkdir()
        self.assertEqual(self.api("init",other),{"ok":True,"check":None})
        self.assertIsNone(duo.read(other/".duo/config.json")["check"])

    def test_api_init_errors(self):
        self.api("init",self.r/"missing",code=2)
        self.api("init",self.proj)
        config=self.proj/".duo/config.json"
        original=config.read_bytes()
        (self.proj/"pytest.ini").touch()
        self.api("init",self.proj,code=2)
        self.assertEqual(config.read_bytes(),original)

    def test_windows_store_python(self):
        self.freeze()
        stub=r"C:\Local\Microsoft\WindowsApps\python3.exe"
        choices={"python3":stub,"python":"other","py":"launcher"}
        with (patch.object(duo,"WIN",True),patch.object(duo.shutil,"which",side_effect=choices.get),
              patch.object(Path,"stat") as stat):
            stat.return_value.st_size=0
            self.assertEqual(duo.python_interpreter(),["other"])
            choices["python"]=r"C:\Local\Microsoft\WindowsApps\python.exe"
            self.assertEqual(duo.python_interpreter(),["py","-3"])
            choices.pop("py")
            with self.assertRaisesRegex(duo.Stop,"python"):
                duo.python_interpreter()
            stat.return_value.st_size=100
            self.assertEqual(duo.python_interpreter(),[stub])

    def test_frozen_sandbox_json(self):
        self.freeze()
        with self.mock_checks('{"api":1,"frozen":true}'):
            self.assertTrue(self.api("doctor")["ok"])
        for output in (duo.__version__,json.dumps([duo.__version__]),
                       '{"api":2,"frozen":true}','{"api":true,"frozen":true}',
                       '{"api":1,"frozen":false}','{"api":1,"frozen":1}',
                       json.dumps({"api":1,"version":duo.__version__})):
            with self.subTest(output=output),self.mock_checks(output):
                result=self.api("doctor")
                self.assertFalse(result["ok"])
                self.assertIn("沙盒自检失败",result["error"])

    def test_double_click_pauses(self):
        out=io.StringIO()
        with patch.object(duo,"launched_by_double_click",return_value=True),patch.object(duo.sys,"argv",["duo-core"]),\
             patch("builtins.input",return_value="") as pause,contextlib.redirect_stdout(out):
            duo.main()
        pause.assert_called_once()
        self.assertIn("setup.exe",out.getvalue())
        self.assertIn("usage:",out.getvalue())
        with patch.object(duo,"WIN",False):
            self.assertFalse(duo.launched_by_double_click())
    def call(self,method,code=0,**params):
        return self.api("call",method,data=params,code=code)
    def chat(self):
        project=str(self.proj)
        self.call("project-open",project=project)
        session=self.call("chat-new",project=project)["id"]
        return dict(project=project,session=session)
    def card(self,title="导出清单"):
        return dict(reply="请确认规格",questions=[],ready=True,
                    spec=dict(title=title,goal="便于对账",changes=["添加导出按钮"],
                              acceptance=["能打开 CSV"],out_of_scope=["不改登录"]))
    def mock_chat(self,*cards):
        def response(card):
            if isinstance(card,Exception):
                return card
            raw='{"type":"system"}\n'+json.dumps(dict(type="result",structured_output=card),ensure_ascii=False)
            return 0,raw,raw
        self.stack.enter_context(patch.object(duo,"prepare_environment"))
        self.stack.enter_context(patch.object(duo,"command",return_value=["claude"]))
        return self.stack.enter_context(patch.object(duo,"call",side_effect=[response(c) for c in cards]))
    def test_chat_sessions(self):
        project=str(self.proj)
        self.call("chat-new",project=project,code=2)
        p=self.chat()
        self.assertRegex(p["session"],r"^[a-f0-9]{12}$")
        first=self.call("chat-get",**p)
        self.assertEqual((first["title"],first["state"],first["messages"]),("新需求","open",[]))
        second=self.call("chat-new",project=project,title="报表")
        self.assertEqual(set(second),{"id","title","state","created_at"})
        self.assertEqual(second["title"],"报表")
        rows=self.call("chat-list",project=project)
        self.assertEqual(rows,[dict(second,updated_at=second["created_at"]),{k:v for k,v in first.items() if k!="messages"}])
        self.mock_chat(self.card())
        self.call("chat-send",**p,text="导出")
        self.assertEqual(self.call("chat-delete",**p),{"ok":True})
        self.call("chat-get",**p,code=2)
        self.assertEqual(duo.sql("SELECT id FROM messages WHERE session=?",(p["session"],)),[])
        self.assertEqual(self.call("chat-list",project=project),rows[:1])
    def test_chat_title_length(self):
        project=str(self.proj)
        self.call("project-open",project=project)
        title="需求"*40
        row=self.call("chat-new",project=project,title="  "+title+"多余部分")
        self.assertEqual(row["title"],title)
        self.assertEqual(self.call("chat-get",project=project,session=row["id"])["title"],title)
    def test_chat_title_leak(self):
        project=str(self.proj)
        self.call("project-open",project=project)
        for prefix in ("","字"*75,"字"*80):
            with self.subTest(length=len(prefix)),self.assertRaisesRegex(duo.Stop,"疑似密钥"):
                duo.dispatch("chat-new",dict(project=project,title=prefix+"sk-"+"x"*24))
        self.assertEqual(self.call("chat-list",project=project),[])
    def test_chat_send(self):
        p=self.chat()
        self.call("agent-save",id="deep",name="深",cli="claude",model="opus",effort="medium")
        cfg=dict(claude_model="custom",effort="low",timeout=17,exclude=["Hidden"])
        self.call("config-set",project=p["project"],config=cfg,memory="项目记忆",task="原任务")
        for name in ("hidden",".env","credentials.txt"):
            (self.proj/name).write_text("ignored")
        ask=dict(reply="请补充",questions=["导出格式？"],ready=False,spec=None)
        calls=self.mock_chat(ask,self.card(),self.card())
        a=self.call("chat-send",**p,text="导出清单")
        self.call("config-set",project=p["project"],config=dict(cfg,reviewer="deep"))
        b=self.call("chat-send",**p,text="CSV")
        messages=self.call("chat-get",**p)["messages"]
        self.assertEqual([(m["role"],m["text"],m["card"]) for m in messages],
                         [("user","导出清单",None),("assistant",ask["reply"],ask),
                          ("user","CSV",None),("assistant",b["text"],self.card())])
        self.assertEqual(messages[1::2],[a,b])
        self.assertEqual([m["id"] for m in messages],sorted(m["id"] for m in messages))
        for call,model,effort in zip(calls.call_args_list,["custom","opus"],["low","medium"]):
            cmd,cwd,timeout,prompt=call.args
            self.assertEqual(cmd[:-1],["claude","-p","--safe-mode","--model",model,"--effort",effort,
                "--permission-mode","dontAsk","--tools","","--disallowedTools","mcp__*","--strict-mcp-config",
                "--no-session-persistence","--output-format","stream-json","--verbose","--json-schema"])
            self.assertEqual(json.loads(cmd[-1]),duo.CHAT_SCHEMA)
            self.assertEqual(timeout,17)
            self.assertFalse(cwd.is_relative_to(self.proj))
            self.assertTrue(prompt.startswith(duo.CHAT_PROMPT))
            context=json.loads(prompt[len(duo.CHAT_PROMPT):])
            self.assertEqual((context["files"],context["memory"],context["task"]),(["note.md"],"项目记忆","原任务"))
            self.assertNotIn("original",prompt)
        for text in ("导出清单","导出格式？","CSV"):
            self.assertIn(text,prompt)
        paths=[f"docs/{i}.md" for i in range(401)]
        with patch.object(duo,"project_files",return_value=((s,self.proj/s,0) for s in paths)):
            self.call("chat-send",**p,text="继续")
        context=json.loads(calls.call_args.args[3][len(duo.CHAT_PROMPT):])
        self.assertEqual(context["files"],paths[:400])
    def test_chat_invalid_reply(self):
        p=self.chat()
        card=self.card()
        bad=[None,{},dict(card,spec=None),dict(card,questions=["还需确认？"]),dict(card,ready=1),
             dict(card,reply="字"*2001),dict(card,ready=False,questions=["?"]*6),dict(card,questions=[1],ready=False),
             dict(card,spec={"title":"缺少字段"}),dict(card,spec=dict(card["spec"],changes=[False])),
             dict(card,extra=True),duo.Stop("timeout")]
        self.mock_chat(*bad)
        for i in range(len(bad)):
            with self.subTest(i=i),self.assertRaisesRegex(duo.Stop,"Claude 没有给出有效回复"):
                duo.dispatch("chat-send",dict(p,text=str(i)))
        self.assertEqual([(m["role"],m["text"]) for m in self.call("chat-get",**p)["messages"]],
                         [("user",str(i)) for i in range(len(bad))])
        self.call("chat-accept",**p,code=2)
    def test_chat_limits_and_ownership(self):
        p=self.chat()
        other=self.r/"other"
        other.mkdir()
        self.call("project-open",project=str(other))
        self.assertEqual(self.call("chat-list",project=str(other)),[])
        calls=self.mock_chat(self.card())
        for method in ("chat-get","chat-send","chat-accept","chat-delete"):
            self.call(method,project=str(other),session=p["session"],text="x",code=2)
        for text in ("字"*2667,"sk-"+"x"*25):
            self.call("chat-send",**p,text=text,code=2)
        self.assertEqual(self.call("chat-get",**p)["messages"],[])
        with contextlib.closing(duo.db()) as con,con:
            con.executemany("INSERT INTO messages(project,session,role,text,created_at) VALUES(?,?,'user','x',?)",
                            [(p["project"],p["session"],duo.now())]*38)
        calls.assert_not_called()
        self.call("chat-send",**p,text="a"*8000)
        self.call("chat-send",**p,text="x",code=2)
        self.assertEqual(len(self.call("chat-get",**p)["messages"]),40)
        calls.assert_called_once()
        self.call("project-forget",project=p["project"])
        self.call("chat-get",**p,code=2)
    def test_chat_history(self):
        p=self.chat()
        calls=self.mock_chat(*[duo.Stop("offline")]*8)
        for i in range(8):
            self.call("chat-send",**p,text=f"消息{i}"+"字"*2600,code=2)
        prompt=calls.call_args.args[3]
        self.assertNotIn("消息0",prompt)
        for i in range(1,8):
            self.assertIn(f"消息{i}",prompt)
        history=json.loads(prompt[len(duo.CHAT_PROMPT):])["history"]
        self.assertLessEqual(len(json.dumps(history,ensure_ascii=False,separators=(",",":")).encode()),60000)
        self.assertEqual(len(self.call("chat-get",**p)["messages"]),8)
    def test_chat_accept(self):
        p=self.chat()
        cfg=dict(task_file="tasks/需求.md",check=["@python"])
        self.call("config-set",project=p["project"],config=cfg,task="旧任务")
        self.mock_chat(self.card("旧卡"),self.card("新卡\r\n第二行"),
                       dict(reply="再确认",questions=["还有吗？"],ready=False,spec=None))
        for text in ("导出","调整","还有"):
            self.call("chat-send",**p,text=text)
        task=self.call("chat-accept",**p)["task"]
        self.assertEqual((self.proj/".duo"/cfg["task_file"]).read_bytes(),task.encode())
        self.assertNotIn("\r",task)
        self.assertNotIn("旧卡",task)
        for s in ("# 新卡","目标","便于对账","改动","添加导出按钮","验收","能打开 CSV","不做的事","不改登录"):
            self.assertIn(s,task)
        self.assertEqual(self.call("chat-get",**p)["state"],"accepted")
        self.assertEqual(duo.read(self.proj/".duo/config.json"),cfg)
    def test_chat_task_paths(self):
        p=self.chat()
        self.mock_chat(self.card())
        self.call("chat-send",**p,text="导出")
        for path in ("../note.md",str(self.old),"config.json"):
            cfg=dict(task_file=path)
            self.call("config-set",project=p["project"],config=cfg)
            self.call("chat-accept",**p,code=2)
            self.assertEqual(duo.read(self.proj/".duo/config.json"),cfg)
            self.assertEqual(self.old.read_bytes(),b"original")
            self.assertEqual(self.call("chat-get",**p)["state"],"open")
    def test_chat_serve(self):
        p=self.chat()
        req=dict(id=42,method="chat-list",params=dict(project=p["project"]))
        out=io.StringIO()
        with patch.object(duo,"prepare_environment"):
            duo.serve(io.BytesIO(json.dumps(req).encode()),out)
        self.assertEqual(json.loads(out.getvalue().splitlines()[-1]),
                         dict(id=42,result=self.call("chat-list",project=p["project"])))
    def test_agents(self):
        rows=self.call("agents")
        self.assertEqual({r["id"]:(r["cli"],r["builtin"]) for r in rows},{"codex":("codex",1),"claude":("claude",1)})
        fast=self.call("agent-save",id="codex-fast",name="快",cli="codex",model="gpt-x",effort="low")
        self.assertEqual((fast["model"],fast["effort"],fast["builtin"]),("gpt-x","low",0))
        auto=self.call("agent-save",name="自动",cli="claude",model="opus",effort="medium")
        self.assertRegex(auto["id"],r"^claude-[0-9a-f]{6}$")
        for bad in (dict(name="x",cli="claude",effort="high"),dict(id="Bad ID",name="x",cli="codex",effort="high"),
                    dict(name="x",cli="codex",effort="max"),dict(name="",cli="codex",effort="high"),
                    dict(name="x",cli="gemini",effort="high"),dict(id="codex-fast",name="x",cli="claude",model="m",effort="high"),
                    dict(name="x",cli="codex",model="a b",effort="high")):
            self.call("agent-save",code=2,**bad)
        self.call("agent-save",id="claude",name="Claude · Opus",cli="claude",model="opus",effort="high")
        self.assertEqual(duo.agent_profile("claude","claude")["model"],"opus")
        self.call("agent-delete",id="codex",code=2)
        self.assertEqual(self.call("agent-delete",id="codex-fast"),{"ok":True})
        self.call("agent-delete",id="codex-fast",code=2)
        self.call("nope",code=2)
    def test_profiles_in_run(self):
        duo.dispatch("agent-save",dict(id="codex-fast",name="快",cli="codex",model="gpt-x",effort="low"))
        duo.dispatch("agent-save",dict(id="claude-deep",name="深",cli="claude",model="opus",effort="medium"))
        duo.init_project(self.proj)
        cfg=duo.read(self.proj/".duo/config.json")
        cfg.update(check=["@python"],implementer="codex-fast",reviewer="claude-deep")
        duo.save(self.proj/".duo/config.json",cfg)
        seen=[]
        def spy(cmd,*a,**k):
            seen.append(cmd)
            return self.invoke(cmd,*a,**k)
        args=self.parse("run",str(self.proj),"--task","x")
        self.assertEqual((args.codex_model,args.codex_effort,args.claude_model,args.claude_effort),("gpt-x","low","opus","medium"))
        with patch.object(duo,"call",side_effect=spy):duo.run_stage(args)
        cod=next(c for c in seen if c[0]=="codex" and "exec" in c)
        rev=next(c for c in seen if c[0]=="claude")
        self.assertIn('model_reasoning_effort="low"',cod)
        self.assertEqual(cod[cod.index("--model")+1],"gpt-x")
        self.assertEqual((rev[rev.index("--model")+1],rev[rev.index("--effort")+1]),("opus","medium"))
        receipt=duo.read(self.folder()/"receipt.json")
        self.assertEqual((receipt["codex_effort"],receipt["claude_effort"]),("low","medium"))
        args=self.parse("run",str(self.proj),"--task","x","--effort","high","--codex-model","m1","--reviewer","claude")
        self.assertEqual((args.codex_model,args.codex_effort,args.claude_model,args.claude_effort),("m1","high","sonnet","high"))
        cfg.update(implementer="missing")
        duo.save(self.proj/".duo/config.json",cfg)
        with self.assertRaises(duo.Stop):self.parse("run",str(self.proj),"--task","x")
        cfg.update(implementer="claude-deep")
        duo.save(self.proj/".duo/config.json",cfg)
        with self.assertRaises(duo.Stop):self.parse("run",str(self.proj),"--task","x")
        for bad in ({"implementer":"Bad"},{"base_branch":"a..b"},{"release":{"file":"v","pattern":"no group"}},
                    {"release":{"file":"../v","pattern":"(x)"}},{"release":{"file":"v"}}):
            duo.save(self.proj/".duo/config.json",bad)
            with self.assertRaises(duo.Stop):self.parse("run",str(self.proj),"--task","x")
    def test_memory(self):
        cfg=dict(duo.DEFAULTS,task_file="TASK.md",check=["@python"])
        self.api("config-set",self.proj,data=dict(config=cfg,task="改 note",memory="用 UTF-8\r\n保持简洁"))
        self.assertEqual(self.api("config-get",self.proj)["memory"],"用 UTF-8\n保持简洁")
        self.api("config-set",self.proj,data=dict(config=cfg,task="改 note"))
        self.assertEqual(self.api("config-get",self.proj)["memory"],"用 UTF-8\n保持简洁")
        for bad in ("x"*8001,"key sk-"+"a"*30,5):
            self.api("config-set",self.proj,data=dict(config=cfg,memory=bad),code=2)
        prompts=[]
        def spy(cmd,cwd,timeout,prompt=None,*a,**k):
            prompts.append(prompt or "")
            return self.invoke(cmd,cwd,timeout,prompt,*a,**k)
        with patch.object(duo,"call",side_effect=spy):duo.run_stage(self.args)
        self.assertIn("保持简洁",prompts[0])
        self.assertIn("保持简洁",next(p for p in prompts if "独立审查员" in p))
        (self.proj/".duo/MEMORY.md").write_text("ghp_"+"a"*30,encoding="utf-8")
        with self.assertRaises(duo.Stop):duo.run_stage(self.args)
    def test_projects_and_settings(self):
        self.assertEqual(self.call("projects"),[])
        row=self.call("project-open",project=str(self.proj))
        self.assertEqual((row["name"],row["exists"],row["initialized"]),("有 空格",True,False))
        other=self.r/"other"
        other.mkdir()
        self.call("project-open",project=str(other))
        self.assertEqual([r["path"] for r in self.call("projects")],[str(other),str(self.proj)])
        self.call("project-open",project=str(self.r/"missing"),code=2)
        self.call("project-open",project=str(duo.ROOT),code=2)
        self.call("project-forget",project=str(other))
        self.assertEqual(len(self.call("projects")),1)
        self.assertEqual(self.call("setting-get",key="update.auto"),{"value":None})
        self.call("setting-set",key="update.auto",value={"on":True})
        self.assertEqual(self.call("setting-get",key="update.auto"),{"value":{"on":True}})
        self.call("setting-set",key="Bad Key",value=1,code=2)
        self.call("runs",limit=-1,code=2)
        self.call("events",id="last",after="x",code=2)
    def test_serve(self):
        reqs=[{"id":1,"method":"version"},{"id":2,"method":"nope"},"not json",{"id":3,"method":"projects"},
              {"id":4,"method":"config-get","params":{"project":str(self.proj)}},{"id":5,"method":"watch","params":{"id":"bad"}}]
        raw="\n".join(r if isinstance(r,str) else json.dumps(r) for r in reqs)+"\n"
        out=io.StringIO()
        with patch.object(duo,"prepare_environment"):
            duo.serve(io.BytesIO(raw.encode()),out)
        lines=[json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual(lines[0],{"event":"ready","version":duo.__version__})
        by={l.get("id"):l for l in lines[1:]}
        self.assertEqual(by[1]["result"]["version"],duo.__version__)
        self.assertIn("未知方法",by[2]["error"])
        self.assertEqual(by[None]["error"],"无效请求")
        self.assertEqual(by[3]["result"],[])
        self.assertFalse(by[4]["result"]["initialized"])
        self.assertIn("格式",by[5]["error"])
    def test_watcher(self):
        run=self.r/"state/runs/20260101-000000-0000abcd"
        run.mkdir(parents=True)
        (run/"events.jsonl").write_bytes(b'{"n":1}\n{"n":2}\n{"n":3')
        got=[]
        w=duo.Watcher(got.append)
        self.assertEqual(w.start("last",after=1),{"run":run.name})
        time.sleep(0.5)
        with (run/"events.jsonl").open("ab") as f:f.write(b'}\n')
        duo.save(run/"status.json",{"state":"passed","round":1})
        time.sleep(0.7)
        w.stop()
        events=[g for g in got if g["event"]=="run-event"]
        self.assertEqual([(e["seq"],e["data"]) for e in events],[(2,{"n":2}),(3,{"n":3})])
        statuses=[g for g in got if g["event"]=="run-status"]
        self.assertEqual(statuses[-1]["data"]["status"],{"state":"passed","round":1})
        with self.assertRaises(duo.Stop):w.start("last",after=-1)
    def test_github_slug(self):
        for url,slug in (("https://github.com/a/b.git","a/b"),("git@github.com:a-b/c.d.git","a-b/c.d"),
                         ("https://github.com/a/b","a/b"),("https://gitlab.com/a/b",None),("",None)):
            self.assertEqual(duo.github_slug(url),slug)
    def test_git_flow(self):
        import subprocess as sp, shutil
        if not shutil.which("git"):self.skipTest("git missing")
        g=lambda cwd,*a:sp.run(["git",*a],cwd=cwd,check=True,capture_output=True,encoding="utf-8").stdout.strip()
        origin=self.r/"origin.git"
        g(self.r,"init","-q","--bare","-b","main",str(origin))
        g(self.proj,"init","-q","-b","main")
        for k,v in (("user.name","T"),("user.email","t@e"),("commit.gpgsign","false"),("tag.gpgsign","false")):
            g(self.proj,"config",k,v)
        (self.proj/"ver.py").write_text('VERSION = "1.2.3"\n')
        g(self.proj,"add","-A")
        g(self.proj,"commit","-qm","init")
        g(self.proj,"remote","add","origin",str(origin))
        g(self.proj,"push","-q","origin","main")
        duo.init_project(self.proj)
        cfg=duo.read(self.proj/".duo/config.json")
        cfg.update(check=["@python"],release={"file":"ver.py","pattern":'VERSION = "([^"]+)"'})
        duo.save(self.proj/".duo/config.json",cfg)
        st=self.call("git-status",project=str(self.proj))
        self.assertEqual((st["repo"],st["branch"],st["base"],st["dirty"],st["release"]),(True,"main","main",[],True))
        self.call("git-commit",project=str(self.proj),message="x",code=2)
        self.call("git-branch",project=str(self.proj),name="main",code=2)
        self.call("git-branch",project=str(self.proj),name="bad..name",code=2)
        self.old.write_text("dirty")
        self.call("git-branch",project=str(self.proj),name="feat/x",code=2)
        self.old.write_bytes(b"original")
        self.assertEqual(self.call("git-branch",project=str(self.proj),name="feat/x")["branch"],"feat/x")
        self.call("git-commit",project=str(self.proj),message="x",code=2)
        self.args.task_file=None
        duo.run_stage(self.args)
        run=self.folder()
        self.call("git-commit",project=str(self.proj),message="x",run=run.name,code=2)
        duo.apply(run)
        self.call("git-commit",project=str(self.proj),message="ghp_"+"a"*30,run=run.name,code=2)
        done=self.call("git-commit",project=str(self.proj),message="改 note",run=run.name)
        self.assertEqual((done["branch"],sorted(done["files"]),done["pushed"]),("feat/x",["new.txt","note.md"],True))
        self.assertEqual(g(origin,"log","-1","--format=%s","feat/x"),"改 note")
        self.call("git-pr",project=str(self.proj),title="t",code=2)
        info=self.call("release-info",project=str(self.proj))
        self.assertEqual((info["version"],info["tag"],info["exists"]),("1.2.3","v1.2.3",False))
        self.call("release",project=str(self.proj),tag="v9.9.9",code=2)
        g(self.proj,"tag","v1.2.3","HEAD")
        self.assertTrue(self.call("release",project=str(self.proj),tag="v1.2.3")["exists"])
        self.assertEqual(g(origin,"rev-parse","v1.2.3^{commit}"),g(origin,"rev-parse","main"))
        self.call("release",project=str(self.proj),tag="v1.2.3",code=2)
        cfg.pop("release")
        duo.save(self.proj/".duo/config.json",cfg)
        self.call("release-info",project=str(self.proj),code=2)
    def test_versions_match(self):
        root=Path(duo.__file__).resolve().parent
        desk=root/"desktop"
        if not desk.is_dir():
            self.skipTest("desktop/ not present")
        found={"package.json":json.loads((desk/"package.json").read_text(encoding="utf-8"))["version"],
               "tauri.conf.json":json.loads((desk/"src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["version"],
               "Cargo.toml":re.search(r'(?m)^version = "([^"]+)"',(desk/"src-tauri/Cargo.toml").read_text(encoding="utf-8")).group(1)}
        self.assertEqual(found,dict.fromkeys(found,duo.__version__))
    def test_updater_pubkey(self):
        conf=Path(duo.__file__).resolve().parent/"desktop/src-tauri/tauri.conf.json"
        if not conf.is_file():
            self.skipTest("desktop/ not present")
        import base64
        updater=json.loads(conf.read_text(encoding="utf-8"))["plugins"]["updater"]
        self.assertIn("minisign public key",base64.b64decode(updater["pubkey"]).decode())
        self.assertTrue(all(u.startswith("https://github.com/ZILINYE/codex-claude-duo/") for u in updater["endpoints"]))
if __name__=="__main__":unittest.main()
