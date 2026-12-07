import json
import sys
from typing import Callable, List, NamedTuple, Optional, TextIO, Tuple

from .checks import check_loan
from .load import parse_document
from .model import FEE_TABLES, MAX_FILE_BYTES, Finding, InputError

USAGE = "expected [--json] [--fee-table current|hr9237] FILE..."
Reader = Callable[[str], bytes]
NL = chr(10)


class Options(NamedTuple):
    as_json: bool
    table: str
    files: List[str]


def read_file(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        raise InputError("cannot read the file")
    if len(data) > MAX_FILE_BYTES:
        raise InputError("the file is larger than %d bytes" % MAX_FILE_BYTES)
    return data


def parse_args(argv: List[str]) -> Options:
    as_json = False
    table: Optional[str] = None
    files: List[str] = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--json" and not as_json:
            as_json = True
        elif arg == "--fee-table" and table is None and index + 1 < len(argv) and argv[index + 1] in FEE_TABLES:
            table = argv[index + 1]
            index += 1
        elif arg.startswith("--"):
            raise InputError(USAGE)
        else:
            files.append(arg)
        index += 1
    if not files:
        raise InputError(USAGE)
    return Options(as_json, table or "current", files)


def main(argv: List[str], out: Optional[TextIO] = None, err: Optional[TextIO] = None, reader: Reader = read_file) -> int:
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    current = ""
    found: List[Finding] = []
    summaries: List[Tuple[str, str, List[Tuple[str, str]]]] = []
    try:
        options = parse_args(argv)
        for path in options.files:
            current = path
            document = parse_document(reader(path))
            for loan in document.loans:
                result = check_loan(path, document.tables, loan, options.table)
                found.extend(result.findings)
                summaries.append((path, loan.id, result.figures))
    except InputError as problem:
        err.write("error: %s%s%s" % (current + ": " if current else "", problem, NL))
        return 2
    errors = sum(1 for f in found if f.severity == "error")
    warnings = sum(1 for f in found if f.severity == "warning")
    line = "files: %d, loans: %d, errors: %d, warnings: %d" % (len(options.files), len(summaries), errors, warnings)
    if options.as_json:
        rows = [{"file": f.file, "loan": f.loan, "check": f.check, "severity": f.severity, "message": f.message} for f in found]
        loans = [{"file": path, "id": lid, "figures": dict(figures)} for path, lid, figures in summaries]
        out.write(json.dumps({"fee_table": options.table, "summary": line, "findings": rows, "loans": loans}, indent=2) + NL)
    else:
        text = "".join("%s:%s %s %s: %s" % (f.file, f.loan, f.check, f.severity, f.message) + NL for f in found)
        for path, lid, figures in summaries:
            text += "%s:%s summary: %s" % (path, lid, " ".join("%s=%s" % (k, v) for k, v in figures) or "none") + NL
        out.write(text + line + NL)
    return 1 if errors else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
