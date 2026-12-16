"""Write the requirement tables of each phase into REQUIREMENTS.md, one section per phase."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "REQUIREMENTS.md")
HEADER = ["# Requirements and verification", "",
          "Written by the scripts from `results/data/`. All results are OpenFAST simulations of the IEA 15 MW "
          "reference turbine with the ROSCO controller.", ""]


def write_section(phase, title, reqs):
    """phase: 'D1', 'D2', ...; reqs: list of (id, requirement, ok, result). Other sections are kept."""
    sections = {}
    if os.path.isfile(PATH):
        txt = open(PATH).read()
        for m in re.finditer(r"^## (D\d+) - .*?(?=^## D\d+ - |\Z)", txt, flags=re.S | re.M):
            sections[m.group(1)] = m.group(0).rstrip() + "\n"
    lines = [f"## {phase} - {title}", "", "| ID | Requirement | Result | Status |", "|---|---|---|---|"]
    for a, b, c, d in reqs:
        lines.append(f"| {a} | {b} | {d} | {'pass' if c else 'fail'} |")
    sections[phase] = "\n".join(lines) + "\n"
    body = "\n".join(sections[k] for k in sorted(sections, key=lambda s: int(s[1:])))
    open(PATH, "w").write("\n".join(HEADER) + "\n" + body)
