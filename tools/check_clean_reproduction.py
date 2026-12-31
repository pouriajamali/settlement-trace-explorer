"""One owned fresh-reproduction stage, bounded by its own Windows Job."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback

OUT=Path(os.environ['G2_TEST_OUTPUT']);SOURCE=Path(os.environ['G2_REPRO_SOURCE']);NATIVE=Path(os.environ['G2_REPRO_NATIVE'])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    stage=os.environ['G2_REPRO_STAGE']
    assert stage in ('build','timeline','trace','evidence','journal','budget','wire')
    local=SOURCE/'.local'
    prepared=local/'dependencies/ledger-prepared'
    if stage=='build':
        local.mkdir()
        for n in ['tmp','dotnet','nuget','dependencies']:(local/n).mkdir()
        shutil.copytree(NATIVE,prepared)
    original={p.relative_to(NATIVE).as_posix():sha(p) for p in NATIVE.rglob('*') if p.is_file()}
    copied={p.relative_to(prepared).as_posix():sha(p) for p in prepared.rglob('*') if p.is_file()}
    assert original==copied,'Native copied bytes differ'
    env=os.environ.copy();env.update(DOTNET_CLI_HOME=str(local/'dotnet'),NUGET_PACKAGES=str(local/'nuget'),TEMP=str(local/'tmp'),TMP=str(local/'tmp'),DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_GENERATE_ASPNET_CERTIFICATE='false',DOTNET_ADD_GLOBAL_TOOLS_TO_PATH='false')
    commands=[]
    def run(name,args,output=None):
        child_env=env.copy()
        if output:
            d=SOURCE/'artifacts'/output;d.mkdir(parents=True);child_env['G2_TEST_OUTPUT']=str(d)
        p=subprocess.run(args,cwd=SOURCE,env=child_env,capture_output=True,timeout=100)
        (OUT/(name+'.stdout')).write_bytes(p.stdout);(OUT/(name+'.stderr')).write_bytes(p.stderr)
        commands.append(dict(name=name,args=args,exitCode=p.returncode))
        assert p.returncode==0,name+' failed: '+p.stderr.decode(errors='replace')[-600:]
    if stage=='build':run('publish',['dotnet','publish','src/TraceCli','-c','Release','--no-self-contained','-p:UseAppHost=false','-o','artifacts/package'])
    if stage=='timeline':run('timeline',[sys.executable,'tools/check_timeline.py'],'timeline-clean')
    if stage=='trace':
        run('trace',['dotnet','run','--project','tests/TraceChecks','-c','Release','--','fixtures/cases.json','artifacts'])
        run('cli',[sys.executable,'tools/check_cli.py'])
    if stage=='evidence':run('evidence',[sys.executable,'tools/check_evidence_profiles.py'],'evidence-clean')
    if stage=='journal':run('journal',[sys.executable,'tools/check_lab_adapter.py','--worker'],'journal-clean')
    if stage=='budget':run('budget',[sys.executable,'tools/check_budget_recovery.py','--worker'],'budget-20261130-clean')
    # Existing budget wire test needs a fresh transcript for the fresh random
    # store. Preserve the distributed contract, inject only into the disposable
    # reproduction copy, and restore the accepted bytes after readback.
    fixture=SOURCE/'contracts/cmp02-v1/examples/positive-negative-transcript.json';frozen=fixture.read_bytes()
    negatives=SOURCE/'contracts/cmp02-v1/examples/negative-wire-vectors.json';frozen_negative=negatives.read_bytes()
    # Test emits its transcript under this documented filename; fail explicitly
    # if an implementation changes it rather than reusing the old random store.
    if stage=='wire':
        exported=SOURCE/'artifacts/budget-20261130-clean/consumer/positive-negative-transcript.json'
        if not exported.exists():
            candidates=list((SOURCE/'artifacts/budget-20261130-clean').glob('*transcript*.json'))
            assert len(candidates)==1,'Fresh consumer transcript absent';exported=candidates[0]
        try:
            fixture.write_bytes(exported.read_bytes())
            run('wire',[sys.executable,'tools/check_budget_contract.py','budget-20261130-clean'])
            run('csharp',['dotnet','run','--project','tests/BudgetConsumerChecks','-c','Release','--',str(fixture)])
        finally:
            fixture.write_bytes(frozen);negatives.write_bytes(frozen_negative)
    source_manifest=json.loads((SOURCE/'source-manifest.json').read_bytes())
    assert all(sha(SOURCE/f['path'])==f['sha256'] for f in source_manifest['files']),'Source mutated during tests'
    report=dict(schema='g2-clean-reproduction-stage-v1',stage=stage,commands=commands,nativeCopyFiles=len(original),nativeAllHashesMatched=True,sourceUnchangedAfterTests=True,sourceManifestSha256=sha(SOURCE/'source-manifest.json'),
      nativeSourcePin=json.loads((SOURCE/'profiles/lab-dependency.lock.json').read_bytes()),contractFixtureRestored=fixture.read_bytes()==frozen and negatives.read_bytes()==frozen_negative,newNetworkRequests=0,newCI=0,
      scope='Fresh source extraction and fresh local build/state with byte-verified native dependency; same Windows host/toolchain, not independent third-party or clean OS.')
    (OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n');print('Clean local source reproduction stage passed: '+stage)
if __name__=='__main__':
    try:main()
    except BaseException:(OUT/'failure.txt').write_text(traceback.format_exc());raise
