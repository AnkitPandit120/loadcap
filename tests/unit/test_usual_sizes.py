"""The sizes of well-known commands, used until loadcap has measured a command itself."""
from loadcap import cli, run_sizes
from loadcap.usual_sizes import usual


def sizes(cpu, ram, cmd, learned=None, estimate=None, program=""):
    s = run_sizes.choose(cpu, ram, learned, estimate, program, usual(cmd))
    return s.cpu, s.ram


def test_run_explicit_two_is_given_not_the_default():
    a = cli.build_parser().parse_args(["run", "--cpu", "2", "--ram", "2", "--", "cargo", "build"])
    assert (a.cpu, a.ram) == (2.0, 2.0)
    assert sizes(a.cpu, a.ram, a.cmd[1:]) == (2.0, 2.0)       # not the cargo sizes


def test_command_default_sizes_match_on_basename_and_subcommand():
    cases = [
        (["cargo", "build", "--release"], (6.0, 8.0)),
        (["/opt/homebrew/bin/cargo", "test"], (4.0, 4.0)),
        (["next", "build"], (4.0, 6.0)),
        (["xcodebuild", "-scheme", "App"], (6.0, 8.0)),
        (["npm", "run", "build"], (4.0, 4.0)),
        (["./gradlew", "build"], (4.0, 6.0)),
        (["pytest", "-q"], (4.0, 4.0)),
        (["python3", "-m", "pytest", "tests"], (4.0, 4.0)),
        (["py.test", "-q"], (4.0, 4.0)),
        (["npx", "next", "build"], (4.0, 6.0)),
        (["pnpm", "build"], (4.0, 4.0)),
        (["yarn", "run", "build"], (4.0, 4.0)),
        (["uv", "run", "pytest", "-q"], (4.0, 4.0)),
        (["env", "CI=1", "timeout", "600", "cargo", "build"], (6.0, 8.0)),
        (["make", "-C", "dir", "build"], (4.0, 4.0)),          # a flag value in the subcommand slot
        (["echo", "hi"], None),
        (["sh", "-c", "true"], None),
    ]
    for cmd, expected in cases:
        assert sizes(None, None, cmd) == (expected or (2.0, 2.0)), cmd


def test_parallelism_in_the_command_sets_cpu():
    cases = [
        (["pytest", "-n", "3"], (3.0, 4.0)),
        (["pytest", "-n3"], (3.0, 4.0)),
        (["pytest", "--numprocesses", "5"], (5.0, 4.0)),
        (["pytest", "--numprocesses=2"], (2.0, 4.0)),
        (["pytest", "-n", "auto"], (4.0, 4.0)),                # no number: the table value
        (["make", "-j8"], (8.0, 4.0)),
        (["make", "-j", "8", "build"], (8.0, 4.0)),
        (["make", "--jobs=3"], (3.0, 4.0)),
        (["make", "--jobs", "3"], (3.0, 4.0)),
        (["make", "-j"], (4.0, 4.0)),                          # bare -j is "unlimited": no number
        (["make", "-j", "build"], (4.0, 4.0)),
        (["cargo", "build", "-j2"], (2.0, 8.0)),
        (["cargo", "build", "-j", "2"], (2.0, 8.0)),
        (["ninja", "-j16"], (16.0, 4.0)),
        (["python3", "-m", "pytest", "-n", "6"], (6.0, 4.0)),
        (["py.test", "-n2"], (2.0, 4.0)),
        (["uv", "run", "pytest", "-n", "3"], (3.0, 4.0)),
        (["cargo", "run", "--", "-j", "9"], (2.0, 2.0)),       # for the program that cargo starts
        (["make", "-j" + "9" * 400], (4.0, 4.0)),              # no number of workers: ignored
        (["echo", "-j8"], (2.0, 2.0)),                         # not a known parallel program: ignored
    ]
    for cmd, expected in cases:
        assert sizes(None, None, cmd) == expected, cmd


def test_explicit_flags_win_over_parallelism_and_the_table_per_flag():
    assert sizes(1.0, None, ["pytest", "-n", "4"]) == (1.0, 4.0)
    assert sizes(None, 1.0, ["make", "-j8"]) == (8.0, 1.0)
    assert sizes(1.0, 1.0, ["cargo", "build", "--release"]) == (1.0, 1.0)
    assert sizes(1.0, None, ["cargo", "build"]) == (1.0, 8.0)


def test_what_was_learned_or_estimated_counts_more():
    learned = {"cpu_cores": 3.0, "ram_gb": 5.0, "runs": 2}
    assert sizes(None, None, ["cargo", "build", "-j", "9"], learned) == (3.0, 5.0)
    assert sizes(None, None, ["cargo", "build"], None, {"cpu_cores": 5.0, "ram_gb": None}) == (5.0, 8.0)
    # a daemon does the work of gradle, so what was measured may be only a part of it: the larger of the two
    assert sizes(None, None, ["gradle", "build"], learned, None, "gradle") == (4.0, 6.0)


def test_the_line_says_where_a_size_comes_from():
    line = lambda *cmd: run_sizes.choose(None, None, None, usual=usual(cmd)).line({})  # noqa: E731
    assert line("cargo", "build") == "loadcap run: leasing 6 cores and 8 GB (usual for cargo build)"
    assert line("make", "-j8") == "loadcap run: leasing 8 cores and 4 GB (8 workers in the command; usual for make)"
