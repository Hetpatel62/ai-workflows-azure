"""Measures real accuracy against the deployed app. Usage: python scripts/evaluate.py https://your-app"""
import json, os, sys, httpx
base, cases, ok = sys.argv[1].rstrip("/"), json.load(open("eval/questions.json")), 0
codes = {"public": "", "staff": os.getenv("STAFF_CODE", ""), "manager": os.getenv("MANAGER_CODE", "")}
assert codes["staff"] and codes["manager"], "Set STAFF_CODE and MANAGER_CODE"
for c in cases:
    r = httpx.post(f"{base}/api/ask", json={"question": c["q"]}, headers={"x-access-code": codes[c["role"]]}, timeout=90)
    r.raise_for_status()
    a = r.json()
    good = a["declined"] if c["expect"] is None else (not a["declined"] and c["expect"].lower() in a["answer"].lower())
    ok += good
    print("PASS" if good else "FAIL", c["role"], c["q"], "->", a["answer"])
print(f"{ok}/{len(cases)} passed")
sys.exit(ok != len(cases))
