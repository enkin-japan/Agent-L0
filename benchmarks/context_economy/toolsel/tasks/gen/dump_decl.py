import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # …/toolsel
import run_toolsel as R
sb = R.Sandbox.make(None); sb.enter()
try:
    w = R.build_world(sb)
    out = {"core": R.core_names(w), "metas": w.ts.metas_catalog, "skills": w.skills,
           "summaries": w.ts.summaries, "physical": list(w.ts.physical), "avail": w.availability}
    p = sys.argv[1]
    open(p, "w").write(json.dumps(out, ensure_ascii=False, indent=1, default=str))
finally:
    sb.leave(remove=True)
