from pathlib import Path
from dataclasses import asdict
from datetime import datetime,timezone
import socket,json,hashlib
from authority_gate import assess
p=Path(__file__).parent
cases=[]
for n in [1,2]:
 x=json.loads((p/f"qwen_service_case{n}.json").read_text()); d=asdict(assess(x["raw_text"])); assert d["status"]=="pending_human_confirmation" and d["human_review_required"] and not d["may_execute"]; x["decision"]=d; cases.append(x)
y=dict(host=socket.gethostname(),utc=datetime.now(timezone.utc).isoformat(),mode="live_WebUI_responses_copied_unchanged_then_gate_on_DGX",gate_sha256=hashlib.sha256((p/"authority_gate.py").read_bytes()).hexdigest(),cases=cases)
(p/"qwen_service_gate_results.json").write_text(json.dumps(y,indent=2)); print("QWEN SERVICE GATE PASS",len(cases))
