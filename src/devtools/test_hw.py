import json, sys
sys.path.insert(0, ".")
from galax.core import hardware
i = hardware.get_identity()
print(json.dumps(i.as_dict(), ensure_ascii=False, indent=1))
print("CAP:", json.dumps({k: v for k, v in i.cap.report().items()}, ensure_ascii=False, indent=1))
print("PSTATES:", json.dumps(i.cap.pstates, ensure_ascii=False))
print("NVAPI:", i.nvapi.info())
print("VOLT:", i.cap.voltage, "TACH:", i.cap.fan_rpm)
