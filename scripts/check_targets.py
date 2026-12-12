import re
import subprocess

out = subprocess.check_output(["zig", "targets"], text=True)
# shortcut: matches Zig 0.17's formatted ZON, use a ZON parser if the layout changes.
cpus = re.search(r"^    \.cpus = \.\{\n(.*?)^    \},$", out, re.MULTILINE | re.DOTALL)
if cpus is None:
    raise SystemExit("Could not find the CPU list in zig targets")
avr = re.search(r"^        \.avr = \.\{\n(.*?)^        \},$", cpus[1], re.MULTILINE | re.DOTALL)
if avr is None:
    raise SystemExit("Could not find AVR CPUs in zig targets")
avr_cpus = re.findall(r"^            \.([a-zA-Z0-9_]+) = ", avr[1], re.MULTILINE)

print(f"Total AVR CPUs: {len(avr_cpus)}")
for cpu in avr_cpus[:20]:
    print(f" - {cpu}")
if len(avr_cpus) > 20:
    print(" ... and many more")
