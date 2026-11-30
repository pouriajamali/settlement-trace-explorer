"""One bounded free read-only capture,8 requests total,no retry,under owned Job."""
import json
import os
from pathlib import Path
from evidence_cli import capture
from adapters.evidence_profiles import replay

out=Path(os.environ['G2_TEST_OUTPUT'])
trace=capture('publicnode,cloudflare')
(out/'native-capture.json').write_text(json.dumps(trace,indent=2)+'\n')
result=replay(trace)
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(dict(observations=len(trace['observations']),statuses=[o['status'] for o in result['observations']],comparison=result['comparisons'])))
