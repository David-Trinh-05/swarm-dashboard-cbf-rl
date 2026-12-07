# Results and how to check them

Every number the README relies on, where it comes from, and whether it was reproduced on a second run. Last re-run: 2026-12-07.

| Status | Meaning |
| --- | --- |
| **Reproduced** | Re-run from a clean checkout; the output matches the committed record. |
| **Source data missing** | The number is stated in the repository, but the raw files it came from are not published, so it cannot be re-checked here. |
| **Not re-run** | Needs hardware, assets or a flight setup that this check did not use. |

## Claims

| Claim | Value | Evidence | Command | Status |
| --- | --- | --- | --- | --- |
| Offline regression suite | 329 tests and 99 subtests pass | pytest output | `PYTHON=.venv/bin/python bash scripts/test-core.sh` | **Reproduced** (19.7 s). The CI job `core` runs the same script. |
| CBF-RL point-mass benchmark | `mission_v1` completes 5/5 scenarios, the goal-only baseline 3/5 | [`mission-v1.json`](benchmarks/cbf-rl/mission-v1.json) | `cbf_rl_evaluate.py --model cbf_rl_policy_mission_v1.json` | **Reproduced.** The output is byte-identical to the committed JSON. The CI job `offline-benchmark` repeats this comparison on every push. |
| `mission_v1` safety margins | Minimum CBF margin +0.847 m (`offset_swap`), minimum physical distance 7.441 m (`perpendicular_crossing`), 0 hold frames | same JSON | same | **Reproduced** |
| Earlier policies fail the same suite | `v1` and `v2` complete 1/5 each (verdict FAIL) | [`v1.json`](benchmarks/cbf-rl/v1.json), [`v2.json`](benchmarks/cbf-rl/v2.json) | `cbf_rl_evaluate.py --model cbf_rl_policy_v1.json` (and `v2`) | **Reproduced**, byte-identical. Both commands exit with code 1 by design. |
| Fault handling in the benchmark | Missing covariance, stale state and invalid source each fail closed with zero velocity; a one-step covariance gap recovers on the next valid sample | `faults` block of each JSON | same | **Reproduced** |
| PX4 SITL telemetry smoke test | 2/2 vehicles online, disarmed, fresh telemetry, system IDs 1 and 2 | [`smoke.json`](benchmarks/sitl/smoke.json) | `./run_all.sh --smoke` | **Reproduced.** The new `smoke.json` is identical to the committed one. |
| SITL flight gates in the [roadmap](../CBF_RL_ROADMAP.md) (shadow and active flights, for example 797/797 covariance samples, 538/518 station-keeping samples, a 14.341 / 14.331 m margin at 20 m/s) | as written in the roadmap | `artifacts/*.json` named in the roadmap | none published | **Source data missing.** `artifacts/` is git-ignored, so the traces are not in the repository. **Not re-run:** these flights need the `x500_custom` setup. |
| RGB target tracking, camera, gimbal and LiDAR on the custom X500 | described in the README | none published | [runbook](../RUN_FULL_STACK.md) | **Not re-run.** Needs the external `x500_custom` assets. |

## The benchmark in detail

`mission_v1` against the goal-only baseline, from `mission-v1.json`:

| Scenario | `mission_v1` | Min CBF margin | Min distance | Baseline | Min CBF margin | Min distance |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| `perpendicular_crossing` | success | +1.793 m | 7.441 m | fail (800 steps, 630 hold frames) | −2.097 m | 4.251 m |
| `offset_swap` | success | +0.847 m | 7.503 m | fail (122 hold frames) | −2.574 m | 4.074 m |
| `unequal_crossing` | success | +1.679 m | 7.734 m | success | +0.132 m | 6.130 m |
| `vertical_separation` | success | +2.178 m | 8.833 m | success | +0.032 m | 6.688 m |
| `unseen_same_orbit_phase` | success | +2.986 m | 7.551 m | success | +2.939 m | 7.503 m |

The evaluator is deterministic: two runs produce the same bytes. That also means there is no run-to-run spread to report, because there is one seed and one set of scenarios.

## What these results do not show

- **Point-mass model, two vehicles, five scenarios.** The benchmark does not include PX4 dynamics, sensor noise from a real camera, or more than two vehicles.
- **Not a held-out test.** The training report inside `cbf_rl_policy_mission_v1.json` lists six training scenarios (`parallel`, `active_parallel_20m`, `diagonal_crossing`, `head_on_swap`, `same_orbit_close_phase`, `same_orbit_safe_phase`). None of the five evaluation scenarios is among them. The repository does not record whether the evaluation suite was fixed before `mission_v1` was designed, and `v1` and `v2` fail on the same suite, so read 5/5 as a regression check on a known suite rather than a generalization result.
- **The smoke test is telemetry only.** It starts two stock X500 instances headless, checks that fresh position data arrives and that both vehicles are disarmed. No vehicle flies and no CBF runs in it.
- **The PX4 tree used for the re-run is not stock.** It is PX4 `85df8c2` with 13 locally modified files (the follow-target message and task, MAVLink message handling, collision-prevention parameters and SITL airframe settings). The smoke test was not tried against an unmodified `85df8c2` build, so "stock X500" describes the airframe and world, not the PX4 source tree.
- **Flight results are historical.** The roadmap records what happened at each gate with the runtime revision of that day. Without the raw traces they are a log, not something a reader can re-check.

## Environment of the re-run

| | |
| --- | --- |
| OS | Ubuntu 24.04.4 LTS, 20 threads, 15 GB RAM |
| Python | 3.12.3, packages as pinned in `requirements.txt` and `requirements-test.txt` (NumPy 2.4.4, pytest 8.4.2) |
| SITL | PX4 `85df8c2` with local changes (above), ROS 2 Jazzy, Gazebo Sim 8.11.0, `px4_msgs` `a1045ec`, telemetry workspace `1f9ef33` |
| Record in the repository | Ubuntu 24.04.4, Gazebo Sim 8.15.0 ([`benchmarks/sitl/README.md`](benchmarks/sitl/README.md)). Both runs report PASS. |

## Run the checks yourself

The first two need only Python 3.12. See the [README](../README.md#run-the-offline-checks) for setup.

```bash
PYTHON=.venv/bin/python bash scripts/test-core.sh
.venv/bin/python cbf_rl_evaluate.py --model cbf_rl_policy_mission_v1.json --output /tmp/mission-v1.json
cmp /tmp/mission-v1.json docs/benchmarks/cbf-rl/mission-v1.json   # no output means identical
```

The smoke test needs a built PX4 SITL tree, ROS 2 Jazzy, Gazebo Harmonic, Mosquitto and the Micro XRCE-DDS Agent. See [the prerequisites](benchmarks/sitl/README.md).
