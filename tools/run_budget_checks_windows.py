"""Reuse unchanged G2 Job limits; no hosted CI or baseline guard mutation."""
from run_lab_checks_windows import main
import sys

if __name__=='__main__':
    output=sys.argv[1] if len(sys.argv)==2 else 'budget-20261130'
    if not output.startswith('budget-20261130'):raise SystemExit('Owned dated output prefix required')
    main('check_budget_recovery.py',output)
