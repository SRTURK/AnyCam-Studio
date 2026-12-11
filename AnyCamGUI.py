"""AnyCam entry point for the packaged build.

No arguments  -> GUI (tkinter).
`--cli ...`   -> run the original command line, so the GUI can render in a child process
                 and keep torch out of the window process.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main(argv: list[str]) -> int:
    if "--cli" in argv:
        rest = argv[:]
        rest.remove("--cli")
        from anycam.cli import main as cli_main
        sys.argv = ["anycam"] + rest
        return cli_main()
    from anycam.gui import main as gui_main
    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
