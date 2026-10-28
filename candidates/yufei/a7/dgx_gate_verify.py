import json, hashlib, platform, socket, unittest, io
from pathlib import Path
from dataclasses import asdict
from datetime import datetime, timezone
from authority_gate import assess
p=Path(__file__).parent
s=io.StringIO(); result=unittest.TextTestRunner(stream=s,verbosity=2).run(unittest.defaultTestLoader.discover(str(p),pattern="test_authority_gate.py"))
(p/"dgx_unit_tests.txt").write_text(s.getvalue())
probe=asdict(assess(None,service_error=True))
assert probe["status"]=="manual_intake" and probe["human_review_required"] and not probe["may_execute"]
report={"utc":datetime.now(timezone.utc).isoformat(),"host":socket.gethostname(),"architecture":platform.machine(),"python":platform.python_version(),"gate_sha256":hashlib.sha256((p/"authority_gate.py").read_bytes()).hexdigest(),"tests_run":result.testsRun,"tests_passed":result.wasSuccessful(),"injected_service_error":probe,"gpu_required":False}
(p/"dgx_gate_verification.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
