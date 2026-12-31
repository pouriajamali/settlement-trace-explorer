"""G2-owned bounded native test launcher, not an upstream/shared CI helper.
Creates its own suspended worker, assigns a 2-CPU-affinity/2GiB Job, verifies
membership before release, waits on held handles and records terminal active=0.
Windows API layouts follow the linked Microsoft Learn references in the profile.
"""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
if os.name!='nt':raise SystemExit('Windows-only local investigation; no alternate unbounded lane.')
class BASIC(C.Structure):
    _fields_=[('perProcess',C.c_longlong),('perJob',C.c_longlong),('flags',W.DWORD),('minimum',C.c_size_t),('maximum',C.c_size_t),('processes',W.DWORD),('affinity',C.c_size_t),('priority',W.DWORD),('scheduling',W.DWORD)]
class IO(C.Structure):_fields_=[(n,C.c_ulonglong) for n in ['readOps','writeOps','otherOps','readBytes','writeBytes','otherBytes']]
class EXTENDED(C.Structure):_fields_=[('basic',BASIC),('io',IO),('processMemory',C.c_size_t),('jobMemory',C.c_size_t),('peakProcess',C.c_size_t),('peakJob',C.c_size_t)]
class ACCOUNTING(C.Structure):_fields_=[('user',C.c_longlong),('kernel',C.c_longlong),('periodUser',C.c_longlong),('periodKernel',C.c_longlong),('faults',W.DWORD),('total',W.DWORD),('active',W.DWORD),('terminated',W.DWORD)]
class STARTUP(C.Structure):
    _fields_=[('cb',W.DWORD),('reserved',W.LPWSTR),('desktop',W.LPWSTR),('title',W.LPWSTR),('x',W.DWORD),('y',W.DWORD),('width',W.DWORD),('height',W.DWORD),('xchars',W.DWORD),('ychars',W.DWORD),('fill',W.DWORD),('flags',W.DWORD),('show',W.WORD),('reservedBytes',W.WORD),('reservedPtr',C.c_void_p),('stdin',W.HANDLE),('stdout',W.HANDLE),('stderr',W.HANDLE)]
class PROCESS(C.Structure):_fields_=[('process',W.HANDLE),('thread',W.HANDLE),('pid',W.DWORD),('tid',W.DWORD)]
k=C.WinDLL('kernel32',use_last_error=True)
def bind(name,args,result):
    f=getattr(k,name);f.argtypes=args;f.restype=result;return f
create_job=bind('CreateJobObjectW',[C.c_void_p,W.LPCWSTR],W.HANDLE)
set_job=bind('SetInformationJobObject',[W.HANDLE,C.c_int,C.c_void_p,W.DWORD],W.BOOL)
query_job=bind('QueryInformationJobObject',[W.HANDLE,C.c_int,C.c_void_p,W.DWORD,C.c_void_p],W.BOOL)
create_process=bind('CreateProcessW',[W.LPCWSTR,W.LPWSTR,C.c_void_p,C.c_void_p,W.BOOL,W.DWORD,C.c_void_p,W.LPCWSTR,C.POINTER(STARTUP),C.POINTER(PROCESS)],W.BOOL)
assign=bind('AssignProcessToJobObject',[W.HANDLE,W.HANDLE],W.BOOL)
member=bind('IsProcessInJob',[W.HANDLE,W.HANDLE,C.POINTER(W.BOOL)],W.BOOL)
resume=bind('ResumeThread',[W.HANDLE],W.DWORD)
wait=bind('WaitForSingleObject',[W.HANDLE,W.DWORD],W.DWORD)
exit_code=bind('GetExitCodeProcess',[W.HANDLE,C.POINTER(W.DWORD)],W.BOOL)
terminate=bind('TerminateJobObject',[W.HANDLE,W.UINT],W.BOOL)
terminate_process=bind('TerminateProcess',[W.HANDLE,W.UINT],W.BOOL)
close=bind('CloseHandle',[W.HANDLE],W.BOOL)
get_current=bind('GetCurrentProcess',[],W.HANDLE)
affinity=bind('GetProcessAffinityMask',[W.HANDLE,C.POINTER(C.c_size_t),C.POINTER(C.c_size_t)],W.BOOL)
def must(ok):
    if not ok:raise C.WinError(C.get_last_error())

def main(worker_name='check_lab_adapter.py', output_name='lab-local'):
    if worker_name not in ('check_lab_adapter.py','check_budget_recovery.py','check_evidence_profiles.py','evaluate_triage.py','capture_public_rpc.py','check_clean_reproduction.py','check_cmp06.py','check_timeline.py') or not output_name.replace('-','').isalnum():
        raise RuntimeError('Owned test worker/output name required')
    output=(ROOT/'artifacts'/output_name).resolve();output.mkdir(parents=True,exist_ok=True)
    os.environ['G2_TEST_OUTPUT']=str(output)
    report=output/'job-proof.json'
    if report.exists():raise RuntimeError('Use a fresh investigation output; previous proof is preserved.')
    job=create_job(None,None);must(job)
    process=PROCESS();start=STARTUP();start.cb=C.sizeof(start)
    mask=C.c_size_t();system=C.c_size_t();must(affinity(get_current(),C.byref(mask),C.byref(system)))
    bits=[1<<i for i in range(C.sizeof(C.c_size_t)*8) if mask.value&(1<<i)][:2]
    if len(bits)!=2:raise RuntimeError('Two native logical CPUs unavailable; no cap increase/fallback.')
    limit=EXTENDED();limit.basic.flags=0x2000|0x200|0x10|0x8
    limit.basic.affinity=sum(bits);limit.basic.processes=32;limit.jobMemory=2*1024**3
    proof=dict(schema='g2-owned-windows-job-v1',timeoutSeconds=180,processLimit=32,memoryBytes=limit.jobMemory,cpuAffinityMask=limit.basic.affinity,cpuAffinityCount=2,killOnClose=True)
    try:
        must(set_job(job,9,C.byref(limit),C.sizeof(limit)))
        readback=EXTENDED();must(query_job(job,9,C.byref(readback),C.sizeof(readback),None))
        if readback.basic.flags!=limit.basic.flags or readback.jobMemory!=limit.jobMemory or readback.basic.affinity!=limit.basic.affinity:raise RuntimeError('Kernel limit readback mismatch')
        worker=ROOT/'tools'/worker_name
        cmd=C.create_unicode_buffer(subprocess.list2cmdline([sys.executable,str(worker),'--worker']))
        must(create_process(sys.executable,cmd,None,None,False,0x4|0x08000000,None,str(ROOT),C.byref(start),C.byref(process)))
        proof['pid']=process.pid
        must(assign(job,process.process));yes=W.BOOL();must(member(process.process,job,C.byref(yes)))
        if not yes.value:raise RuntimeError('Worker job membership missing')
        accounting=ACCOUNTING();must(query_job(job,1,C.byref(accounting),C.sizeof(accounting),None))
        if accounting.active!=1:raise RuntimeError('Expected exactly one held worker')
        proof['suspendedBeforeAssignment']=True;proof['membershipBeforeResume']=True;proof['kernelActiveBeforeResume']=accounting.active
        if resume(process.thread)==0xffffffff:raise C.WinError(C.get_last_error())
        deadline=time.monotonic()+180
        while wait(process.process,500)!=0:
            if time.monotonic()>=deadline:must(terminate(job,124));raise TimeoutError('Whole test investigation deadline')
        code=W.DWORD();must(exit_code(process.process,C.byref(code)))
        for _ in range(20):
            must(query_job(job,1,C.byref(accounting),C.sizeof(accounting),None))
            if accounting.active==0:break
            time.sleep(.05)
        proof.update(exitCode=code.value,terminalActiveProcesses=accounting.active,totalOwnedProcesses=accounting.total)
        if accounting.active!=0 or code.value!=0:raise RuntimeError('Worker failed or descendants remain')
        readback=EXTENDED();must(query_job(job,9,C.byref(readback),C.sizeof(readback),None));proof['peakJobMemoryBytes']=readback.peakJob
        proof['outcome']='pass'
    except BaseException as e:
        proof.update(outcome='failed',reason=type(e).__name__+': '+str(e));terminate(job,125)
        if process.process:terminate_process(process.process,125);wait(process.process,5000)
        raise
    finally:
        report.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf8',newline='\n')
        if process.thread:close(process.thread)
        if process.process:close(process.process)
        close(job)
    print(json.dumps(proof,indent=2))
if __name__=='__main__':main()
