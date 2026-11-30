"""Local-only JSON CLI for cmp02-budget-recovery contract1.0. No fault hooks."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from adapters.lab_budget import Budget, BudgetError, NativeLab

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--journal-cli',required=True)
    p.add_argument('--prepared',required=True)
    commands=p.add_subparsers(dest='command',required=True)
    create=commands.add_parser('create');create.add_argument('root');create.add_argument('cap',type=int)
    apply=commands.add_parser('apply');apply.add_argument('root');apply.add_argument('intent')
    recover=commands.add_parser('recover');recover.add_argument('root');recover.add_argument('request_id')
    status=commands.add_parser('status');status.add_argument('root')
    inspect=commands.add_parser('inspect');inspect.add_argument('root');inspect.add_argument('request_id')
    a=p.parse_args()
    backend=NativeLab(a.journal_cli,a.prepared)
    if a.command=='create':
        result=Budget.create(a.root,a.cap,backend).status()
    else:
        budget=Budget(a.root,backend)
        if a.command=='apply':
            path=Path(a.intent)
            if path.stat().st_size>16384:raise BudgetError('INPUT_LIMIT','INVALID')
            result=budget.apply(path.read_bytes())
        elif a.command=='recover':result=budget.recover(a.request_id)
        elif a.command=='inspect':result=budget.inspect(a.request_id)
        else:result=budget.status()
    print(json.dumps(result,sort_keys=True,separators=(',',':')))
    return 5 if result.get('status')=='UNKNOWN' else 0

if __name__=='__main__':
    try:raise SystemExit(main())
    except BudgetError as e:
        print(json.dumps(dict(status=e.status,code=e.code)),file=sys.stderr)
        raise SystemExit(dict(INVALID=2,CONFLICT=4,UNKNOWN=5,HOLD=6)[e.status])
    except OSError:
        print('{"status":"UNKNOWN","code":"IO_UNKNOWN"}',file=sys.stderr)
        raise SystemExit(5)
