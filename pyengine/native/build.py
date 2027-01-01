"""Compiles the C parts with the computer's C compiler."""

import shutil
import subprocess

from . import LIBRARY, SOURCE


def main():
    compiler = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if compiler is None:
        print("No C compiler found. On a Mac run: xcode-select --install")
        return 1
    # -ffp-contract=off keeps the results the same as Python's on every processor.
    command = [compiler, "-O2", "-ffp-contract=off", "-shared", "-fPIC", "-o", str(LIBRARY),
               str(SOURCE), "-lm"]
    if subprocess.run(command).returncode:
        print("The C parts did not compile. On a Mac, check: xcode-select --install")
        return 1
    print(f"Built {LIBRARY.name}. The engine will use it from the next start.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
