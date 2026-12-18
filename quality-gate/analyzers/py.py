"""ruff over python files (repo config wins; RULES is the no-config fallback)."""

import os
import shutil

from analyzers.analyzer import Analyzer
from analyzers.counters import count_matches
from analyzers.result import AnalyzerResult
from analyzers.toolrun import run_tool_batched

RULES = "F,B,SIM,C4,PL,RUF,C90"
FINDING = r":[0-9]+:[0-9]+: [A-Z]+[0-9]+ "
UNFORMATTED = r"^unformatted: File would be reformatted$"


def repo_config(root):
    """Nearest ruff config at/above root, or None (ruff.toml always counts;
    pyproject.toml only when it holds a [tool.ruff] table)."""
    directory = os.path.abspath(root)
    while True:
        for name in ("ruff.toml", ".ruff.toml"):
            if os.path.isfile(os.path.join(directory, name)):
                return os.path.join(directory, name)
        pyproject = os.path.join(directory, "pyproject.toml")
        if os.path.isfile(pyproject):
            with open(pyproject, encoding="utf-8", errors="replace") as handle:
                if "[tool.ruff" in handle.read():
                    return pyproject
        if directory == os.path.sep:
            return None
        directory = os.path.dirname(directory)


class PyAnalyzer(Analyzer):
    name = "py"
    extensions = frozenset({"py", "pyi"})

    def run(self, files, ctx):
        gf = self.select(files)
        if shutil.which("ruff") is None:
            return AnalyzerResult.skipped(len(gf), "not installed")
        if not gf:
            return AnalyzerResult.skipped(0, "no matching files")
        paths = self.abs_paths(gf, ctx)
        # Repo config wins as in the jsts group: --select would silently
        # REPLACE a configured selection, so it is only the fallback.
        # --output-format concise keeps the path:line:col shape FINDING
        # greps (ruff >=0.16 prints the multi-line "full" form otherwise).
        argv = ["ruff", "check", "--output-format", "concise"]
        if repo_config(ctx.scan_root) is None:
            argv += ["--select", RULES]
        rc, out = run_tool_batched(
            argv, paths, tool="ruff", ok_rc=(0, 1), files=len(gf),
        )
        findings = count_matches(out, FINDING)
        if ctx.strict:
            # QC_STRICT adds formatting consistency on top of the rules.
            frc, fout = run_tool_batched(
                ["ruff", "format", "--check"], paths,
                tool="ruff", ok_rc=(0, 1), files=len(gf),
            )
            rc = rc or frc
            findings += count_matches(fout, UNFORMATTED)
            out = [*out, *fout]
        return AnalyzerResult.emit(rc, len(gf), findings, out)
