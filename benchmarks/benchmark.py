#!/usr/bin/env python3
"""Linux-only deterministic CheckBudget benchmark. No network or app workload.

Run: python benchmarks/benchmark.py --baseline /p/a.py --candidate /p/b.py --output results.json
Sample RSS sum of the runner + all its descendants every 10 ms. Shared pages may
be counted multiple times; this is neither PSS nor a hard system RAM budget.
Pass trusted local Python CLI sources only; they will be executed.
A watchdog stops the direct runner, not necessarily every descendant.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

MEM_MIB, HOLD, CHECKS, POLL = 64, 0.45, 3, 0.01
WORKER = """import sys,time
size=int(sys.argv[1])*1024*1024
buf=bytearray(size)
for pos in range(0,size,4096): buf[pos]=1
time.sleep(float(sys.argv[2]))
assert sum(buf[::4096]) == size//4096
"""
OUTPUT_WORKER = """import sys
blocks=int(sys.argv[1])*16
block=b'x'*65536
for i in range(blocks):
    (sys.stdout.buffer if i%2==0 else sys.stderr.buffer).write(block)
"""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def process_tree(pid: int) -> tuple[int,int,int]:
    # Scan procfs PPid/RSS fields; this also works in Linux emulators that
    # omit /proc/<pid>/task/<tid>/children. Ignore processes that disappear.
    tree={}
    for procdir in Path('/proc').iterdir():
        if not procdir.name.isdecimal():continue
        try:
            info={line.split(':',1)[0]:line.split(':',1)[1].strip()
                  for line in (procdir/'status').read_text().splitlines()
                  if line.startswith(('PPid:','VmRSS:'))}
            tree[int(procdir.name)]=(int(info['PPid']),int(info.get('VmRSS','0').split()[0]))
        except (OSError,KeyError,ValueError):continue
    root_rss=tree.get(pid,(0,0))[1];pending=[pid];seen=set();total=found=0
    while pending:
        current=pending.pop()
        if current in seen or current not in tree:continue
        seen.add(current);total+=tree[current][1];found+=1
        pending.extend(p for p,(parent,_) in tree.items() if parent==current and p not in seen)
    return root_rss,total,found


def measured(command: list[str], cwd: Path) -> dict:
    start=time.perf_counter(); peak_root=peak_tree=peak_count=samples=0
    with subprocess.Popen(command,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as proc:
        while True:
            parent, tree, count=process_tree(proc.pid)
            peak_root=max(peak_root,parent);peak_tree=max(peak_tree,tree);peak_count=max(peak_count,count);samples+=1
            if proc.poll() is not None: break
            if time.perf_counter()-start>30:
                proc.kill();proc.wait();raise TimeoutError('benchmark runner exceeded 30s')
            time.sleep(POLL)
        if peak_root<=0 or peak_tree<=0:raise RuntimeError('No procfs RSS samples; refuse memory claim')
        return dict(wall_seconds=round(time.perf_counter()-start,6), peak_parent_kib=peak_root,
                    peak_tree_kib=peak_tree, peak_process_count=peak_count,samples=samples,exit_code=proc.returncode)


def verify_report(out: Path, expected: list[str]) -> dict:
    report=json.loads((out/'report.json').read_text()); suite=ET.parse(out/'junit.xml').getroot()
    checks=report['checks']; names=[r['name'] for r in checks]
    assert [r['status'] for r in checks]==expected
    assert [c.get('name') for c in suite.findall('testcase')]==names
    assert int(suite.get('tests'))==len(expected)
    counts={s:expected.count(s) for s in ('passed','failed','error','timeout','skipped')}
    assert report['counts']==counts
    assert int(suite.get('failures'))==counts['failed']
    assert int(suite.get('errors'))==counts['error']+counts['timeout']
    assert int(suite.get('skipped'))==counts['skipped']
    for r,c in zip(checks,suite.findall('testcase')):
        assert float(c.get('time'))==r['duration_seconds'] >= 0
        child=c.find({'failed':'failure','error':'error','timeout':'error','skipped':'skipped'}.get(r['status'],'not-present'))
        assert (child is not None)==(r['status']!='passed')
        if r['status']=='timeout': assert child.get('type')=='timeout' and r['reason']=='time limit exceeded'
        if r['status']=='failed': assert r['exit_code']==7
        if r['status']=='skipped': assert r['exit_code'] is None and r['log'] is None
    return report


def command_for(source: Path,cfg: Path,out: Path,extra: tuple[str,...]|list[str]=()) -> list[str]:
    return [sys.executable,str(source),str(cfg),'--output',str(out),*extra]


def parallel(config: Path) -> int:
    checks=json.loads(config.read_text())['checks']
    worker=config.parent/'worker.py'
    expected=[{'name':f'check-{i}','argv':[sys.executable,str(worker),str(MEM_MIB),str(HOLD)],'timeout':10} for i in range(CHECKS)]
    if checks!=expected or worker.read_text()!=WORKER:
        raise ValueError('Parallel baseline accepts only the generated synthetic workload')
    children=[]
    try:
        for c in checks:
            children.append(subprocess.Popen(c['argv'],cwd=config.parent,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
        return int(any(p.wait(timeout=30)!=0 for p in children))
    finally:
        for p in children:
            if p.poll() is None:p.kill();p.wait()


def run(args: argparse.Namespace) -> dict:
    sources={'baseline':args.baseline.resolve(),'candidate':args.candidate.resolve()}
    evidence={'sources':{k:digest(v) for k,v in sources.items()},'environment':{'python':sys.version.split()[0],'linux':os.uname().release,'logical_cpu_count':os.cpu_count(),'sample_period_seconds':POLL},'workload':{'checks':CHECKS,'allocated_bytes_each':MEM_MIB*1024**2,'resident_touch_stride':4096,'hold_seconds_each':HOLD,'output_mode':'discard'},'samples':[], 'output_samples':[], 'report_checks':[]}
    with tempfile.TemporaryDirectory(prefix='checkbudget-benchmark-',dir=args.output.absolute().parent) as tmp:
        root=Path(tmp);worker=root/'worker.py';worker.write_text(WORKER)
        output_worker=root/'output_worker.py'; output_worker.write_text(OUTPUT_WORKER)
        cfg=root/'memory.json';cfg.write_text(json.dumps({'checks':[{'name':f'check-{i}','argv':[sys.executable,str(worker),str(MEM_MIB),str(HOLD)],'timeout':10} for i in range(CHECKS)]}))
        # Rotate run order, no cache flushing. First repetition is cold only in
        # the sense of first invocation; OS page cache is not controlled.
        modes=['baseline','candidate','parallel']
        for repeat in range(args.repeats):
            for mode in modes[repeat%3:]+modes[:repeat%3]:
                out=root/f'memory-{mode}-{repeat}'
                command=[sys.executable,str(Path(__file__).resolve()),'--parallel-worker',str(cfg)] if mode=='parallel' else command_for(sources[mode],cfg,out)
                sample=measured(command,root);assert sample['exit_code']==0
                if mode!='parallel':verify_report(out,['passed']*CHECKS)
                evidence['samples'].append(dict(mode=mode,repeat=repeat,**sample))
                print(mode, repeat, sample,flush=True)
        # Parent memory is sampled separately while a child streams bounded chunks.
        for label,src in sources.items():
            for mib in (1,32):
                for logs in (False,True):
                    cfg=root/f'output-{label}-{mib}-{logs}.json';cfg.write_text(json.dumps({'checks':[{'name':'stream','argv':[sys.executable,str(output_worker),str(mib)],'timeout':10}]}))
                    out=root/f'out-{label}-{mib}-{logs}'
                    s=measured(command_for(src,cfg,out,['--logs'] if logs else []),root);assert s['exit_code']==0
                    report=verify_report(out,['passed']);size=(out/'001.log').stat().st_size if logs else 0
                    assert size==(mib*1024**2 if logs else 0)
                    assert not logs or report['checks'][0]['log']=='001.log'
                    assert logs or report['checks'][0]['log'] is None
                    evidence['output_samples'].append(dict(mode=label,emitted_bytes=mib*1024**2,logs=logs,logged_bytes=size,**s))
        # Report parity: timed out, failed, later selected/unselected and fail-fast.
        cfg=root/'status.json';cfg.write_text(json.dumps({'checks':[{'name':'pass','argv':[sys.executable,'-c','pass']},{'name':'fail','argv':[sys.executable,'-c','raise SystemExit(7)']},{'name':'timeout','argv':[sys.executable,'-c','import time;time.sleep(5)'],'timeout':0.12},{'name':'later','argv':[sys.executable,'-c','pass']}]}))
        for label,src in sources.items():
            for keep in (False,True):
                out=root/f'{label}-status-{keep}';s=measured(command_for(src,cfg,out,['--keep-going'] if keep else []),root);assert s['exit_code']==1
                statuses=['passed','failed','timeout','passed'] if keep else ['passed','failed','skipped','skipped']; r=verify_report(out,statuses)
                evidence['report_checks'].append(dict(mode=label,case='keep-going' if keep else 'fail-fast',statuses=statuses,counts=r['counts']))
        for keep in (False,True):
            out=root/f'candidate-selected-{keep}';extra=['--only','timeout','--only','later']+(['--keep-going'] if keep else [])
            s=measured(command_for(sources['candidate'],cfg,out,extra),root);assert s['exit_code']==1
            statuses=['skipped','skipped','timeout','passed' if keep else 'skipped'];r=verify_report(out,statuses)
            assert r['selected_count']==2 and r['tool_version']=='0.2.0'
            assert [r['checks'][i]['reason'] for i in (0,1)]==['not selected','not selected']
            if not keep: assert r['checks'][3]['reason']=='fail-fast'
            evidence['report_checks'].append(dict(mode='candidate',case='selected-keep-going' if keep else 'selected-fail-fast',statuses=statuses,counts=r['counts'],selected_count=r['selected_count']))
        out=root/'candidate-selected-pass';s=measured(command_for(sources['candidate'],cfg,out,['--only','later']),root);assert s['exit_code']==0
        r=verify_report(out,['skipped','skipped','skipped','passed']);assert r['selected_count']==1
        evidence['report_checks'].append(dict(mode='candidate',case='selected-pass',statuses=[x['status'] for x in r['checks']],counts=r['counts'],selected_count=1))
        out=root/'candidate-unknown';s=measured(command_for(sources['candidate'],cfg,out,['--only','missing']),root);assert s['exit_code']==2 and not out.exists()
        evidence['report_checks'].append(dict(mode='candidate',case='unknown-selection',exit_code=s['exit_code'],output_created=False))
    # Ensure measured source was not changed by concurrent edits mid-run.
    assert all(digest(v)==evidence['sources'][k] for k,v in sources.items())
    evidence['medians']={mode:{key:statistics.median([s[key] for s in evidence['samples'] if s['mode']==mode]) for key in ('wall_seconds','peak_parent_kib','peak_tree_kib','peak_process_count')} for mode in ('baseline','candidate','parallel')}
    return evidence


def main() -> int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--parallel-worker',type=Path)
    p.add_argument('--baseline',type=Path);p.add_argument('--candidate',type=Path)
    p.add_argument('--output',type=Path);p.add_argument('--repeats',type=int,default=4)
    args=p.parse_args()
    if args.parallel_worker:return parallel(args.parallel_worker)
    if not all((args.baseline,args.candidate,args.output)) or not 3<=args.repeats<=10:p.error('baseline, candidate, output, and 3-10 repetitions required')
    if args.output.exists():p.error('Choose a fresh output file')
    result=run(args)
    with args.output.open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['medians'],indent=2));return 0

if __name__=='__main__':raise SystemExit(main())
