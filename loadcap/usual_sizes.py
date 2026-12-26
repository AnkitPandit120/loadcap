"""What well-known commands usually need: the sizes `loadcap run` asks for before it has measured a command itself.

One source for run_sizes.choose(), after what was learned and what the agents' hook estimates. These sizes are guesses,
so the coordinator cuts them to the machine and to the user's caps (core/learned.py, fit_guess): they are never the
reason that a command is refused.
"""
from . import run_sizes

# Sizes `loadcap run` asks for when --cpu and/or --ram are not given and nothing better is known, by command.
# A key is the command words to match: the basename of the program name plus
# its first non-flag word(s) (the subcommand, where a command has one); a
# one-word key matches that program whatever subcommand it was given. Values
# are (CPU cores, RAM GB). A parallelism flag inside the command itself
# (`pytest -n 4`, `make -j4`) wins over the table for CPU only. Anything not
# listed here leases the plain defaults. Keep this table small and honest: it
# exists so the everyday heavy commands are not squeezed into 2 cores and 2 GB.
COMMAND_DEFAULTS = {
    ("cargo", "build"): (6.0, 8.0),
    ("cargo", "test"): (4.0, 4.0),
    ("cargo", "check"): (4.0, 4.0),
    ("xcodebuild",): (6.0, 8.0),
    ("next", "build"): (4.0, 6.0),
    ("vite", "build"): (4.0, 4.0),
    ("npm", "run", "build"): (4.0, 4.0),
    ("yarn", "build"): (4.0, 4.0),
    ("yarn", "run", "build"): (4.0, 4.0),
    ("pnpm", "build"): (4.0, 4.0),
    ("pnpm", "run", "build"): (4.0, 4.0),
    ("make",): (4.0, 4.0),
    ("gmake",): (4.0, 4.0),
    ("ninja",): (4.0, 4.0),
    ("cmake",): (4.0, 4.0),
    ("pytest",): (4.0, 4.0),
    ("playwright", "test"): (4.0, 4.0),
    ("go", "build"): (4.0, 4.0),
    ("go", "test"): (4.0, 4.0),
    ("gradle",): (4.0, 6.0),
    ("gradlew",): (4.0, 6.0),
    ("ffmpeg",): (4.0, 4.0),
}


def table_key(words):
    """The key of COMMAND_DEFAULTS that a command matches, or None if the command is not listed.

    Matching is by program basename plus the first non-flag word(s) (the
    subcommand); the longest match wins, then a program-only entry. Flag
    values that look like words can occupy a subcommand slot (for example
    `make -C dir build`); the program-only entry still catches those.
    """
    if not words:
        return None
    subs = []
    for w in words[1:]:
        if w == "--":
            continue
        if not w.startswith("-"):
            subs.append(w)
        if len(subs) == 2:
            break
    keys = []
    if len(subs) == 2:
        keys.append((words[0], subs[0], subs[1]))
    if subs:
        keys.append((words[0], subs[0]))
    keys.append((words[0],))
    for key in keys:
        if key in COMMAND_DEFAULTS:
            return key
    return None


def _jobs_from(text):
    """A parallelism count from an argument value, or None for `auto`, `0`, junk and friends."""
    try:
        n = float(int(text))
    except (TypeError, ValueError, OverflowError):
        return None
    return n if n > 0 else None


# Programs whose own parallelism flag says how many cores the command will use.
_JOBS_PROG_FLAGS = {"make": ("-j", "--jobs"), "gmake": ("-j", "--jobs"), "ninja": ("-j", "--jobs"),
                    "cargo": ("-j", "--jobs"), "cmake": ("-j", "--jobs"),
                    "pytest": ("-n", "--numprocesses")}


def _parallel_jobs(words):
    """The CPU count a command asks for itself (`pytest -n 4`, `make -j4`, `cargo build -j 2`), or None.

    Accepts the separate (`-j 4`), attached (`-j4`, also inside a short-flag
    cluster like `-kj4`) and `--flag=value` spellings. A bare `-j` means
    "unlimited" to make, and `-n auto` to pytest-xdist: both give no number,
    so they fall back to the table. The last spelling on the command line wins.
    """
    if not words:
        return None
    prog = words[0]
    flags = _JOBS_PROG_FLAGS.get(prog)
    if not flags:
        return None
    short, long_ = flags
    jobs = None
    i = 1
    while i < len(words):
        w = words[i]
        if w == "--":           # what follows is for another program (`cargo run -- -j 9`)
            break
        nxt = words[i + 1] if i + 1 < len(words) else None
        if w == short or w == long_:
            n = _jobs_from(nxt)
            if n is not None:
                jobs = n
            i += 2 if nxt is not None else 1
            continue
        if w.startswith(long_ + "="):
            n = _jobs_from(w[len(long_) + 1:])
            if n is not None:
                jobs = n
        elif w.startswith("-") and not w.startswith("--") and short[1] in w[1:]:
            suffix = w[w.index(short[1]) + 1:]
            if suffix.isdigit():
                jobs = _jobs_from(suffix) or jobs
            elif suffix == "":
                n = _jobs_from(nxt)
                if n is not None:
                    jobs = n
                i += 1          # the next word was this flag's value (or its target): do not rescan it
        i += 1
    return jobs


def usual(cmd):
    """What run_sizes.choose() gets about a command: a list of (sizes, why), the better one first."""
    argv = run_sizes.unwrap(list(cmd))          # (`uv run pytest`, `npx next build`, `python -m pytest`, ...)
    if not argv:
        return []
    words = [run_sizes.program(argv[0])] + argv[1:]
    jobs, key, out = _parallel_jobs(words), table_key(words), []
    if jobs is not None:
        out.append(({"cpu_cores": jobs}, "%g worker%s in the command" % (jobs, "" if jobs == 1 else "s")))
    if key is not None:
        out.append((dict(zip(("cpu_cores", "ram_gb"), COMMAND_DEFAULTS[key])), "usual for %s" % " ".join(key)))
    return out
