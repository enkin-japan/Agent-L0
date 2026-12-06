import sys

target_file = "/Volumes/enkin/project/Agent/colab/compute_ctl.py"
lineno = int(sys.argv[1])
expected_stripped = sys.argv[2]
new_code = sys.argv[3]

with open(target_file, "r") as f:
    lines = f.readlines()

idx = lineno - 1
orig_line = lines[idx]
stripped = orig_line.strip()
if stripped != expected_stripped:
    print(f"MISMATCH at line {lineno}: got {stripped!r} expected {expected_stripped!r}")
    sys.exit(1)

indent = orig_line[: len(orig_line) - len(orig_line.lstrip())]
newline_char = "\n" if orig_line.endswith("\n") else ""
lines[idx] = indent + new_code + newline_char

with open(target_file, "w") as f:
    f.writelines(lines)

print(f"OK mutated line {lineno}: {orig_line.rstrip()!r} -> {lines[idx].rstrip()!r}")
