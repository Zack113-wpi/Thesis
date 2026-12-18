"""`workbench`: start the workbench in the browser (U2).

    workbench [--capture-db <path>] [--tutor-db <path>] [--lessons-dir <path>] [streamlit options]

The three paths are where the pages start (they can be changed in the sidebar); without them, the
paths in config/capture.yaml and config/tutor.yaml. Streamlit's own options (`--server.port 8502`,
`--server.headless true`, ...) are passed on to it. Usage statistics are not sent to Streamlit, and
the workbench listens on this computer only (`--server.address localhost`) unless you pass another
address: anyone who can open it can spend your API key.
"""

from __future__ import annotations

import sys
from pathlib import Path

OURS = ("--capture-db", "--tutor-db", "--lessons-dir")


def split_args(argv: list[str]) -> tuple[list[str], list[str]]:
    """(the page script's arguments, streamlit's options). A flag with a dot is streamlit's."""
    ours, theirs, target = [], [], None
    for arg in argv:
        if target is not None:
            target.append(arg)
            target = None
            continue
        flag = arg.split("=", 1)[0]
        if flag in OURS:
            dest = ours
        elif flag.startswith("--") and "." in flag:
            dest = theirs
        else:
            raise SystemExit(f"workbench: unknown option {arg!r}. Use {', '.join(OURS)} or streamlit options "
                             f"like --server.port 8502.")
        dest.append(arg)
        if "=" not in arg:
            target = dest  # its value comes next
    if target is not None:
        raise SystemExit(f"workbench: {argv[-1]} needs a value.")
    return ours, theirs


def main() -> None:
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        print(__doc__)
        return
    ours, theirs = split_args(sys.argv[1:])
    from streamlit.web import cli as stcli  # only now: importing streamlit is slow

    app = Path(__file__).with_name("app.py")
    defaults = [] if any(a.split("=", 1)[0] == "--server.address" for a in theirs) else ["--server.address", "localhost"]
    sys.argv = ["streamlit", "run", str(app), "--browser.gatherUsageStats", "false", "--client.toolbarMode", "minimal",
                *defaults, *theirs, "--", *ours]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
