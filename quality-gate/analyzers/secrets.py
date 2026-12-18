"""gitleaks over the changed files, or the raw scan root in --all/--dir."""

import os
import shutil

from analyzers.analyzer import Analyzer
from analyzers.counters import count_matches
from analyzers.result import AnalyzerResult
from analyzers.toolrun import run_tool

FINDING = r"^RuleID:"
# gitleaks 8.24.3: `dir` is inherently non-git (--no-git was removed from
# the CLI); -v prints the per-finding blocks the RuleID counter greps.
# `dir` also takes exactly ONE path — extra args are silently dropped and
# the CWD gets scanned instead — so per-file scope means one call per file.
# errors="replace": a finding snippet echoes raw file bytes, so a binary
# hit anywhere in the scanned tree must not crash the output decode.


def config_args(ctx):
    """--config for a scan-root .gitleaks.toml (unless env owns the pick).

    gitleaks discovers .gitleaks.toml only via the TARGET path, so the
    per-file scans of changed mode would silently drop repo rules that a
    whole-root scan applies; explicit --config closes that gap while env
    vars keep their documented higher precedence.
    """
    path = os.path.join(ctx.scan_root, ".gitleaks.toml")
    if not os.path.isfile(path):
        return []
    if os.environ.get("GITLEAKS_CONFIG") or os.environ.get("GITLEAKS_CONFIG_TOML"):
        return []
    return ["--config", path]


class SecretsAnalyzer(Analyzer):
    name = "secrets"

    def run(self, files, ctx):
        if shutil.which("gitleaks") is None:
            return AnalyzerResult.skipped(0, "not installed")
        if not files:
            return AnalyzerResult.skipped(0, "no files to scan")
        argv = ["gitleaks", "dir", "-v", "--redact", "--no-banner"]
        argv += config_args(ctx)
        if ctx.mode == "changed":
            # Scope to the candidates like every other group; batched argv
            # appending is not an option (see the one-path note above).
            rc, out = 0, []
            for path in self.abs_paths(files, ctx):
                one_rc, one_out = run_tool(
                    [*argv, path], tool="gitleaks", ok_rc=(0, 1),
                    files=1, errors="replace",
                )
                rc = rc or one_rc
                out.extend(one_out)
        else:
            # --all/--dir keep the raw root, vendored code included.
            rc, out = run_tool(
                [*argv, ctx.scan_root], tool="gitleaks", ok_rc=(0, 1),
                files=len(files), errors="replace",
            )
        return AnalyzerResult.emit(
            rc, len(files), count_matches(out, FINDING), out
        )
