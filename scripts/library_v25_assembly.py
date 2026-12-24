#!/usr/bin/env python3
"""Map observed v25 function pointers to ELF entries and retain disassembly."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from archive_v20_profile import normalize_asm


def normalize(raw):
    return [re.sub(r"17h[0-9a-f]{16}E", "17hHASHE", op) for op in normalize_asm(raw)]


def capture(binary, report):
    symbols = []
    raw_nm = subprocess.check_output(["nm", "-n", str(binary)], text=True)
    for line in raw_nm.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[1] in ("T", "t") and re.search(r"(?:8portable|3bmi)17h[0-9a-f]{16}E$", fields[2]):
            symbols.append((int(fields[0], 16), fields[2]))
    first = report["runs"][0]
    rows = [json.loads(line) for line in first["stdout"].splitlines()]
    roles = {}
    for r in rows:
        role = r["backend"] + (".new" if r["comparison"] == "ab" and r["arm"] == "right" else ".old")
        if roles.setdefault(role, r["function_address"]) != r["function_address"]:
            raise ValueError("function address changed")
    runtime = sorted(set(roles.values()))
    static = sorted({a for a, _ in symbols})
    if len(runtime) != len(static) or len({a-b for a, b in zip(runtime, static)}) != 1:
        raise ValueError("observed pointers cannot be uniquely mapped by common PIE bias")
    bias = runtime[0] - static[0]
    by_address = {a: name for a, name in symbols}
    result = {"binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
              "raw_nm": raw_nm, "anchor_run": first["name"], "load_bias": bias, "functions": {}}
    for role, address in sorted(roles.items()):
        symbol = by_address[address-bias]
        command = ["objdump", "-d", "--no-show-raw-insn", "--disassemble="+symbol, str(binary)]
        raw = subprocess.check_output(command, text=True)
        result["functions"][role] = {"runtime_address": address, "static_address": address-bias,
                                      "symbol": symbol, "command": command, "raw": raw, "ops": normalize(raw)}
        callees = {}
        for target, name in re.findall(r"\bcall\s+([0-9a-f]+) <([^>]+)>", raw):
            if "blocks_initialized" in name:
                call_command = ["objdump", "-d", "--no-show-raw-insn", "--disassemble="+name, str(binary)]
                body = subprocess.check_output(call_command, text=True)
                callees[name] = {"static_address": int(target, 16), "command": call_command,
                                  "raw": body, "ops": normalize(body)}
        result["functions"][role]["callees"] = callees
    result["comparison"] = {b: {"old_instructions": len(result["functions"][b+".old"]["ops"]),
                               "new_instructions": len(result["functions"][b+".new"]["ops"]),
                               "equal": result["functions"][b+".old"]["ops"] == result["functions"][b+".new"]["ops"]}
                            for b in sorted({r["backend"] for r in rows})}
    for b, comparison in result["comparison"].items():
        old = list(result["functions"][b+".old"]["callees"].values())
        new = list(result["functions"][b+".new"]["callees"].values())
        if old or new:
            if len(old) != 1 or len(new) != 1:
                raise ValueError("ambiguous initialized closure call")
            comparison.update(old_callee_instructions=len(old[0]["ops"]), new_callee_instructions=len(new[0]["ops"]),
                              callee_equal=old[0]["ops"] == new[0]["ops"])
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = capture(a.binary, json.loads(a.report.read_text()))
    a.out.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps(result["comparison"]))
