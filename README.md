# loadcap

**A local queue for builds and tests across coding agents and terminals.**

When several agents start builds at once, your laptop can run out of memory even if each build fits on its own.

[![CI](https://github.com/Ibrahem-al/loadcap/actions/workflows/ci.yml/badge.svg)](https://github.com/Ibrahem-al/loadcap/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

Put `loadcap run` in front of a command. Jobs that fit can run together. If the next one needs
more CPU or RAM than is available, it waits and tells you why. [Set up your agents](#how-agents-use-it).

`--cpu` and `--ram` tell the queue what to expect. A command can use more. Under memory pressure
loadcap can stop a job, and the machine can still swap. [What we measured](docs/benchmark.md).
To end a command that takes too much, add [`--max-ram`](#quickstart).

> **Early release (v0.4.0).** macOS and Linux. Background priority works only on macOS.
> Windows is [experimental](docs/faq.md#does-it-run-on-windows). [FAQ](docs/faq.md) · [Roadmap](docs/ROADMAP.md)

[Website and guides](https://ibrahem-al.github.io/loadcap/) ·
[Diagnose a slow Mac](https://ibrahem-al.github.io/loadcap/mac-slow-parallel-coding-agents/) ·
[Limit CPU](https://ibrahem-al.github.io/loadcap/limit-cpu-of-a-build-macos/) ·
[Limit memory](https://ibrahem-al.github.io/loadcap/limit-memory-of-a-process-macos/)

![A terminal session: a capped job queues until the first one ends](docs/assets/demo.svg)
<sub>Recorded with `scripts/terminal_demo.sh` on a temporary instance.</sub>

## Install

Install with Homebrew without root access.

```bash
brew install ibrahem-al/tap/loadcap
```

Or use pipx or uv with Python 3.9 or newer. loadcap is not on PyPI yet.

```bash
pipx install git+https://github.com/Ibrahem-al/loadcap
# or: uv tool install git+https://github.com/Ibrahem-al/loadcap
```

On Windows, use pipx or uv. If the shell can't find `loadcap`, run `pipx ensurepath` or `uv tool update-shell` and open a new terminal.
[uv](https://docs.astral.sh/uv/getting-started/installation/) can also fetch a newer Python.

<details>
<summary>Install from a clone</summary>

```bash
git clone https://github.com/Ibrahem-al/loadcap && cd loadcap
python3 -m venv .venv && .venv/bin/pip install --upgrade pip
.venv/bin/pip install -e .
source .venv/bin/activate
```

The built dashboard is committed in `loadcap/dashboard`. To change it, run `cd web && npm ci && npm run build`.

</details>

## Quickstart

Try the queue in one terminal before installing a login service or changing any agent files.
On a fresh install, the first job requests all cores but just sleeps. The second prints
`queued` on stderr, then `second job started` on stdout when the first finishes.

```bash
loadcap start
loadcap run --cpu "$(getconf _NPROCESSORS_ONLN)" --ram 0.1 --label first -- sleep 6 &
sleep 1
loadcap run --cpu 1 --ram 0.1 -- echo "second job started"
```

`loadcap start` prints the dashboard URL (normally http://127.0.0.1:7777).
Use `loadcap shutdown` to stop the trial coordinator. If the port is taken,
[change both the port and data folder](docs/configuration.md#another-port).

For a real build, estimate the cores and peak RAM in GB for one run. Adjust these numbers for your project.

```bash
loadcap run --cpu 4 --ram 6 --label "next build" -- npm run build
```

Without estimates, `loadcap run -- pytest` uses earlier measurements, then the
[usual size](docs/agent-integration.md#usual-sizes) of a well-known command, then 2 cores and 2 GB.
Give `--ram` for big jobs. With `--cpu N`, loadcap also asks [some tools](docs/agent-integration.md#workers-inside-a-command)
to use N workers.

- **Queued** means the command is waiting. Check `loadcap status` or press Ctrl-C to leave the queue.
- **Lease refused** means the request cannot fit. The command never starts and loadcap exits with status 1.
- **Coordinator unavailable** means the command runs outside the queue. If the coordinator disappears
  while you wait, loadcap retries for about a minute before running directly.

Three options set limits:

| Option | What it does |
|---|---|
| `--max-wait 90` | Gives up if the command has not started after 90 seconds, and [keeps its place](docs/agent-integration.md#giving-up-after-a-while---max-wait) for 10 minutes. |
| `--strict` | Never runs the command [outside the queue](docs/agent-integration.md#never-without-the-queue---strict). |
| `--max-ram 8` | Ends the command and everything it started when they use [more than 8 GB](docs/agent-integration.md#a-hard-memory-limit). Not on Windows yet. |

Once the command starts, loadcap forwards Ctrl-C and returns its exit code. When loadcap itself refuses or ends
a command, the code and the message [say why](docs/agent-integration.md#how-a-run-can-end).

### Keep it running

`loadcap init` installs a login service (launchd on macOS, systemd on Linux, a startup entry on Windows).
In a terminal it then asks whether to [set up the agents](docs/agent-integration.md#what-loadcap-agents-changes) it finds. Enter means no. On macOS it also builds the sleep and fan helpers if the Xcode Command Line
Tools are available. Without a service, `loadcap run` can start the coordinator from a regular terminal.
Start it before using a sandbox or hook.

`loadcap doctor` tries the queue with two tiny jobs, tests each agent's hook and
[says what is missing](docs/agent-integration.md#check-that-it-works). If loadcap does not start, see
[Troubleshooting](docs/faq.md#it-does-not-start-or-loadcap-run-says-coordinator-unavailable).

Use `loadcap status` to find a job ID, then `loadcap pause <job_id>`, `loadcap resume <job_id>`,
`loadcap stop <job_id>` or `loadcap cancel <job_id>`. To slow jobs down, try `loadcap cap 50`
(50% of the machine) or `loadcap fan quiet`. Undo with `loadcap cap off` or `loadcap fan full`.

**Upgrade** with `brew upgrade loadcap`, `pipx upgrade loadcap` or `uv tool upgrade loadcap`.
Run `loadcap init` again if you installed the service. Otherwise restart with `loadcap shutdown` and `loadcap start`.

### Uninstall

1. Remove Codex, Claude Code and Gemini rules and hooks with `loadcap agents uninstall --all`.
   For Cursor, run `loadcap agents uninstall --cursor .` in each project where you added the rule.
2. Run `loadcap uninstall` to remove the service. Add `--purge` to delete local data too.
3. Use `brew uninstall loadcap`, `pipx uninstall loadcap` or `uv tool uninstall loadcap`.
   For a clone, run `pip uninstall loadcap` in the venv.

![The loadcap dashboard with demo jobs](docs/assets/dashboard.png)
<sub>The dashboard, with five clearly labelled demo jobs (each one a real `loadcap run` wrapping `sleep`)
and a cap of 8 cores, so two run and three wait. Made with `scripts/demo_instance.py`.</sub>

## How agents use it

Say yes when `loadcap init` asks, or choose the line for your agent. Then open a new session.

```bash
loadcap agents install --codex          # ~/.codex/AGENTS.md
loadcap agents install --claude         # ~/.claude/CLAUDE.md and the skill in ~/.claude/skills/loadcap
loadcap agents install --gemini         # ~/.gemini/GEMINI.md
loadcap agents install --cursor .       # .cursor/rules/loadcap.mdc in this project
```

The installer respects `CODEX_HOME` and `CLAUDE_CONFIG_DIR`, backs up existing files and prints
what changed. The [rules](loadcap/agents/rules.md) cover jobs that use more than 2 cores or 2 GB,
need a GPU or take over a minute. Agents are asked to pass them on to subagents. [Remove the rules](#uninstall).

You can also wrap a Make target.

```make
build:
	loadcap run --cpu 6 --ram 8 --label "make build" -- $(MAKE) real-build
```

### A hook that wraps commands for the agent

For Codex CLI and Claude Code, `--hooks` also wraps commands it recognizes, such as `next build`,
`cargo test` and `pytest -n 8`. Use `loadcap run` explicitly for commands the hook skips.

```bash
loadcap agents install --codex --claude --hooks
```

- If the coordinator is down, the hook leaves commands unchanged.
- In [Codex’s default sandbox](docs/agent-integration.md#codex-and-its-sandbox), `loadcap run` can queue
  if the coordinator is already running. Use a regular terminal for `loadcap status` and other controls.
- Review and trust the hook when Codex next starts.
- Time spent in the queue counts toward the agent's own command timeout.

The hook and the loadcap skill also come as a plugin (use one way or the other, and install loadcap first):

```bash
codex plugin marketplace add Ibrahem-al/loadcap && codex plugin add loadcap@loadcap
claude plugin marketplace add Ibrahem-al/loadcap && claude plugin install loadcap@loadcap
```

Gemini CLI has an extension with the rules, the hook and the MCP server (in releases after 0.4.0;
[details](docs/agent-integration.md#gemini-clis-extension)):

```bash
gemini extensions install https://github.com/Ibrahem-al/loadcap
```

What it wraps and what it leaves alone:
[docs/agent-integration.md](docs/agent-integration.md#the-hook-wrapping-heavy-commands-automatically).

### An MCP server

`loadcap mcp` is a stdio MCP server with tools to read the machine's load, ask whether a job would fit, list,
pause, resume or stop jobs, and set the CPU cap:

```bash
codex mcp add loadcap -- loadcap mcp
claude mcp add --scope user loadcap -- loadcap mcp
```

Gemini CLI, desktop apps and the details: [docs/agent-integration.md](docs/agent-integration.md#mcp-server).
The HTTP API for long-running jobs is described there too.

### What agents left running

`loadcap leftovers` lists dev servers, headless browsers, test runs, type checkers and MCP servers whose agent has ended,
with age, CPU, memory, ports, folder and the evidence. It changes nothing. `loadcap leftovers --stop` asks, then ends those
that are certainly left over; a "maybe" is ended only by its id. It needs no coordinator
([how it decides](docs/architecture.md#leftovers)).

## Features

- **Leases and a queue.** Jobs ask for cores, RAM and GPU. A lease is granted only if the job fits in
  free RAM minus a headroom (15 % of the machine's RAM, between 1.5 and 8 GB, unless you set one) and under your caps (cores, RAM, jobs at once, GPU jobs);
  otherwise it waits. A job that fits only without the headroom starts alone after 30 seconds if no loadcap job is running. Priority 1 (someone is waiting) goes before 3 (background).
- **Its own process group per job.** `loadcap run` starts the command with `setsid`, so loadcap can act on
  exactly that group: freeze it (SIGSTOP), continue it, slow it in time slices, or stop it.
- **RAM and swap guard.** Every 2 s it reads swap and memory pressure (`sysctl` on macOS, psutil and PSI
  on Linux). On new swap growth, critical pressure, or free RAM below the headroom, it refuses new leases
  and asks the newest low-priority job to save and stop, escalating to SIGTERM and then SIGKILL only for
  a process it can prove it owns.
- **A memory limit per job.** `--max-ram` ends a runaway job, on macOS and Linux, also when the coordinator isn't running.
- **Live CPU cap and fan limit.** `loadcap cap 40` keeps loadcap jobs near 40 % of the machine by running
  them in shorter slices; `loadcap fan quiet|balanced|<rpm>` slows jobs, then pauses the
  lowest-priority one, while the fans are over your limit, and resumes when it is quiet.
- **Sleep and wake.** A small helper hears "will sleep" (Swift on macOS, systemd-logind on Linux), lets training jobs
  checkpoint and pause, then lets the machine sleep; jobs paused for sleep resume on wake.
- **Training client.** `loadcap/client.py` (standard library only) checkpoints by compute time (at most
  15 minutes of work at risk), restores exact state including RNG and data order, and honours pause, stop
  and cancel. Works on the Mac, and on Colab and Kaggle through an optional self-hosted relay.
  [docs/training-client.md](docs/training-client.md)
- **Dashboard.** A React page served by the coordinator, live over Server-Sent Events: running and queued
  jobs, the guard, caps, history and per-job controls.

## How it works and the safety model

```
agent / shell ──loadcap run──▶ coordinator (127.0.0.1:7777, SQLite in ~/.loadcap)
                                  │  leases, queue, guard, throttle, sleep/wake
                                  ▼
                         your command, in its own process group
```

- **Local only.** The coordinator binds `127.0.0.1`. Requests whose `Host` or `Origin` is not local are
  refused, so a web page in your browser cannot drive it (DNS rebinding, cross-site requests).
- **No root.** It runs as you, from a launchd user agent or a systemd user unit, and only ever signals
  your own processes.
- **It signals only what it started.** The coordinator's signals go out from two functions only (`_signal_job` and
  `_throttle_signal`, enforced by a test that walks the source). A target must be a process group the
  coordinator launched, or a pid or process group a job reported as its own (`self_pid` / `self_pgid`:
  the training client and `loadcap run` do this), and is bound to its exact start time, so a reused pid
  is never hit. If the coordinator dies while something is frozen, a tiny watchdog process continues it.
  The one exception is yours to ask for: `loadcap leftovers --stop` ends processes loadcap did not start, after a question.
- **What that does and does not protect against.** The API has no authentication: any program running as
  you can call it, and the pid binding is a safety invariant against mistakes (a stale pid, a reused pid,
  a job that ended), not proof of who is calling. A local process that lies in a report can get loadcap to
  signal a process of yours, which it could also signal itself.
- **Relaunching is off by default.** Pressing Resume on a job whose process has exited could have the
  coordinator run the job's `resume_cmd`, a shell command that arrived over the API, outside any sandbox
  your agent runs in. That is off unless you turn it on outside the API (`LOADCAP_ALLOW_RELAUNCH=1` in the
  service's environment, or `"allow_relaunch": true` in `~/.loadcap/config.json`, then restart);
  `PUT /settings` cannot change it. While it is off, Resume of such a job asks the agent session that owns
  it to start it again. If you run agents in a sandbox, also see [SECURITY.md](SECURITY.md).
- **No telemetry, no account, no cloud.** Nothing leaves the machine unless you deploy the optional relay
  ([docs/relay.md](docs/relay.md)) and press Publish.
- **The honest boundary.** loadcap governs jobs launched through it (`loadcap run`, or the HTTP API) or
  cooperating through its client. It does not throttle arbitrary apps (the one narrow exception, background
  priority for busy agent child processes while a cap is active, is in the FAQ). An agent that ignores its rules
  is not stopped (the hook catches many such commands, not all); the guard can still refuse it new leases
  and the dashboard shows the pressure.

Details: [docs/architecture.md](docs/architecture.md). The invariants above are pinned by regression
checks that run against isolated instances in CI; the classes of issue they cover are listed in
[docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md).

## Compared with

Use a loop for a known list of jobs, or a shared lock file to run one at a time. loadcap helps when
jobs arrive independently and you want to check both CPU and RAM before starting them.

- [heavy](https://github.com/mokevnin/heavy) for a fixed number of slots, or
  [Agent Task Queue](https://github.com/block/agent-task-queue) for named queues under a shared limit.
- [loadmaster](https://github.com/ktanaka101/loadmaster) for weighted project tasks that keep
  their place after a `--max-wait` timeout.
- [Robosled](https://github.com/robosled/robosled) for memory estimates without a service, or
  [Menisk](https://github.com/MaximeCornaton/menisk) for separate lanes for small and large jobs.

[Versions and hands-on results](docs/comparison.md) from 26 December 2026 cover interrupted jobs,
wrapper crashes and Codex sandbox behavior on macOS.

## Benchmark

**When the jobs need more memory than the machine has.** In four runs per workload on Linux (4 cores, 16 GB RAM,
3 GB swap, loadcap commit `7269cdf` before 0.2.0), the kernel killed 21 of 88 jobs started all at once.
It killed none of the 88 run through loadcap.

| Median time until every job had succeeded | All at once | Through `loadcap run`, sizes declared |
|---|---|---|
| 4 VS Code type-checks | 219 s (8 of 16 jobs killed) | 120 s (0 killed) |
| 6 Grafana builds | 191 s (5 of 24 killed) | 175 s (0 killed) |
| 6 synthetic jobs, 24 GB together | 62 s (8 of 24 killed) | 71 s (0 killed) |
| 6 synthetic jobs, 16.5 GB together | 47 s (0 killed) | 66 s (0 killed) |

The times include starting the killed jobs again. The real builds finished sooner through loadcap, the synthetic
jobs usually later. With sizes declared, one real build ran at a time, so a plain loop over them should take about as
long: what loadcap adds is that separate agents don't have to arrange that. Without sizes, two type-checks together
came within 0.2 GB of running out, so give `--ram` for anything big.
[Method, every run and limits](docs/benchmark.md).

**On a small Mac** (a cloud M1 with 3 cores and 7 GB) it is slowness, not kills: four Excalidraw builds started at once
were not done after 5 minutes in any of four runs. Through loadcap 0.2.1 they took 2.4 to 3.2 minutes; a plain loop would do
about as well. See the [benchmark results and limits](docs/benchmark.md#on-a-mac), including two memory problems fixed in 0.4.0 (#45, #46).

**When the jobs would have fit anyway**, waiting only costs time. `bench/bench.py` starts N synthetic jobs (each holds some RAM and keeps some cores busy) all at once, then
the same jobs through `loadcap run` against an isolated instance, and records wall time, peak RAM in use,
peak swap growth, the highest 1-minute load average and the most jobs running at once.

Measured on an Apple M5 Pro (18 cores, 64 GB, macOS), Python 3.9, on 2026-12-13, with 6 jobs of
1.5 GB and 2 busy cores each for 20 s, and a loadcap cap of 6 cores
([raw result](bench/results/20261213-012039.json)). The machine was not idle: other work was running in
both runs, which is why system CPU and total RAM in use are high in both.

| | All at once | Through `loadcap run` (cap 6 cores) |
|---|---|---|
| Wall time until all 6 finished | 22.8 s | 42.4 s |
| Most jobs running at once | 6 | 3 |
| Peak RAM growth over the start | 6.68 GB | 3.11 GB |
| Peak / mean system CPU (sampled every 0.5 s) | 93.4 % / 78.4 % | 62.5 % / 50.8 % |
| Highest 1-minute load average | 9.85 | 11.38 |
| Peak swap growth | 0 MB | 0 MB |
| Exit codes | all 0 | all 0 |

What this shows: loadcap trades wall time for headroom. Under the cap, half as many jobs ran at once,
the peak extra memory roughly halved, and the machine kept about a third of its CPU free, at the cost
of the batch taking about twice as long. The 1-minute load average is a slow-moving number that this
20-second test doesn't capture well (it is also affected by the other work on the machine). Neither run
swapped, because the test was deliberately kept far below the machine's RAM.

To reproduce: `python bench/bench.py --jobs 6 --ram-gb 1.5 --cpus 2 --seconds 20 --cap-cores 6`.
The script refuses to start if the jobs would need more than half of the RAM available at that moment.

## FAQ

**Can it slow down commands I didn’t wrap?** On macOS, while a CPU cap or fan limit slows jobs,
loadcap can lower the priority of busy child processes of known coding agents.
[What this affects and how to turn it off](docs/faq.md#does-loadcap-throttle-applications-it-did-not-launch).

**What happens if the coordinator crashes?** Running jobs continue. The login service restarts the
coordinator if installed. Otherwise run `loadcap start`. [Check jobs that finished during the outage](docs/faq.md#what-happens-if-the-coordinator-crashes).

**Does it need the Swift helpers?** No. Without them a Mac has no sleep/wake handling and no fan limit;
everything else works.

**Which port and folder?** `127.0.0.1:7777` and `~/.loadcap`. If 7777 is taken, change both together, in your shell
profile so that your agents see it too: `export LOADCAP_PORT=7778 LOADCAP_HOME=~/.loadcap-7778`. Every setting: [docs/configuration.md](docs/configuration.md). API: [docs/API.md](docs/API.md).

More: [docs/faq.md](docs/faq.md).

## Roadmap

cgroup v2 limits on Linux, GPU monitoring off macOS,
editor status-bar integrations, the rest of Windows. The list, with the issues that track it:
[docs/ROADMAP.md](docs/ROADMAP.md).

## Contributing

Issues and pull requests are welcome. `make test` runs the unit tests and every regression suite against
isolated instances (never your running coordinator); `make lint` runs ruff. See
[CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and, for vulnerabilities,
[SECURITY.md](SECURITY.md).

## License

Apache-2.0. Copyright the loadcap authors.
