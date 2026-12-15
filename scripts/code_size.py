#!/usr/bin/env python3
"""Measure source size of each tournament core.

Two measures per file set:
  code lines  lines that are not blank and not comment-only
  code chars  non-whitespace characters outside comments

Comments are // and /* */ (Verilog, TL-Verilog and Bluespec share this
syntax). Comment markers inside double-quoted strings are ignored.

Two file sets per core:
  whole core  every RTL file needed to build the core, testbenches excluded.
              TL-Verilog cores reuse register_file.v, riscv_pkg.vh and
              gpio_mem.v from cores/verilog (their Makefile copies them),
              so those files are counted for them too.
  core logic  whole core minus memories, register file, GPIO peripheral and
              the shared package header. Only reported for Verilog and
              TL-Verilog, where the split is unambiguous.

Usage: python3 scripts/code_size.py [core ...]   (default: all cores)
"""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORES = os.path.join(ROOT, "cores")
SRC_EXT = (".v", ".vh", ".sv", ".tlv", ".bsv")
SHARED_FROM_VERILOG = [
    "verilog/rtl/src/register_file.v",
    "verilog/rtl/include/riscv_pkg.vh",
    "verilog/rtl/peripherals/gpio_mem.v",
]
NOT_CORE_LOGIC = {
    "data_memory.v", "instruction_memory.v", "register_file.v",
    "riscv_pkg.vh", "gpio_mem.v",
    "data_memory_fast.v", "instruction_memory_fast.v",
}


def strip_comments(text):
    out = []
    i, n = 0, len(text)
    in_block = in_line = in_str = False
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_block:
            if c == "*" and nxt == "/":
                in_block = False
                out.append("  ")
                i += 2
                continue
            out.append("\n" if c == "\n" else " ")
        elif in_line:
            if c == "\n":
                in_line = False
                out.append("\n")
            else:
                out.append(" ")
        elif in_str:
            out.append(c)
            if c == "\\" and nxt:
                out.append(nxt)
                i += 2
                continue
            if c in ('"', "\n"):
                in_str = False
        elif c == "/" and nxt == "/":
            in_line = True
            out.append("  ")
            i += 2
            continue
        elif c == "/" and nxt == "*":
            in_block = True
            out.append("  ")
            i += 2
            continue
        else:
            if c == '"':
                in_str = True
            out.append(c)
        i += 1
    return "".join(out)


def measure(paths):
    lines = chars = 0
    for p in paths:
        with open(p, encoding="utf-8", errors="replace") as f:
            for l in strip_comments(f.read()).split("\n"):
                body = "".join(l.split())
                if body:
                    lines += 1
                    chars += len(body)
    return lines, chars


def is_test(path):
    name = os.path.basename(path)
    return "/tb/" in path or name.startswith("Test") or name.startswith("testbench")


def whole_core(core):
    files = [p for p in glob.glob(os.path.join(CORES, core, "rtl", "**", "*"), recursive=True)
             if p.endswith(SRC_EXT) and not is_test(p)]
    if core.startswith("tlverilog"):
        files += [os.path.join(CORES, s) for s in SHARED_FROM_VERILOG]
    return sorted(files)


def core_logic(core, files):
    if core == "verilog" or core.startswith("tlverilog"):
        return [p for p in files if os.path.basename(p) not in NOT_CORE_LOGIC]
    return None


def main(argv):
    cores = argv or sorted(d for d in os.listdir(CORES)
                           if not d.startswith("_") and os.path.isdir(os.path.join(CORES, d, "rtl")))
    rows = []
    for core in cores:
        files = whole_core(core)
        logic = core_logic(core, files)
        w = measure(files)
        c = measure(logic) if logic is not None else None
        rows.append((core, len(files), w, None if logic is None else len(logic), c))
    # Percentages are relative to the hand-written Verilog reference core.
    ref = None
    if os.path.isdir(os.path.join(CORES, "verilog", "rtl")):
        vfiles = whole_core("verilog")
        ref = (measure(vfiles), measure(core_logic("verilog", vfiles)))
    print("| Core | Core logic files | Core logic code lines | Core logic code chars "
          "| Whole core files | Whole core code lines | Whole core code chars |")
    print("|---|---|---|---|---|---|---|")
    for core, nw, w, nl, c in rows:
        def cell(v, base):
            return "%d (%d%%)" % (v, round(100.0 * v / base)) if base else "%d" % v
        if c is None:
            logic_cells = ["n/a", "n/a", "n/a"]
        else:
            logic_cells = [str(nl),
                           cell(c[0], ref[1][0] if ref else None),
                           cell(c[1], ref[1][1] if ref else None)]
        whole_cells = [str(nw),
                       cell(w[0], ref[0][0] if ref else None),
                       cell(w[1], ref[0][1] if ref else None)]
        print("| %s | %s |" % (core, " | ".join(logic_cells + whole_cells)))


if __name__ == "__main__":
    main(sys.argv[1:])
