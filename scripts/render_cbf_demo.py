#!/usr/bin/env python3
"""Render docs/assets/cbf-crossing.gif: mission_v1 vs the goal-only baseline on
the perpendicular_crossing benchmark scenario (point-mass model, no PX4 dynamics).

It reruns the same rollout() the offline gate uses and checks the result against
docs/benchmarks/cbf-rl/mission-v1.json before drawing.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cbf_rl_env import DRONE_IDS, CbfRlEnvironment
from cbf_rl_evaluate import _load_model, evaluation_scenarios
from cbf_rl_policy import ProximityCbfRlPolicy
from cbf_rl_train import rollout

SCENARIO = "perpendicular_crossing"
STEPS_SHOWN, STRIDE, FPS = 800, 8, 10  # the full 40 s episode at 4x speed
DT_S = 0.05


def record(policy, scenario):
    """Run rollout() unchanged while logging every environment step."""
    frames = []
    original = CbfRlEnvironment.step

    def logged(self, actions):
        result = original(self, actions)
        info = result[4]
        frames.append({
            "positions": {d: tuple(self.positions[d][:2]) for d in DRONE_IDS},
            "intervening": any(info[d]["cbf"]["intervention_norm_m_s"] > 1e-6 for d in DRONE_IDS),
            "holding": any(not info[d]["cbf"]["active"] for d in DRONE_IDS),
            "margin": min(float(info[d]["cbf"]["minimum_margin_m"]) for d in DRONE_IDS),
        })
        return result

    CbfRlEnvironment.step = logged
    try:
        run = rollout(policy, scenario)
    finally:
        CbfRlEnvironment.step = original
    return run, frames


def main() -> int:
    policy, _ = _load_model(ROOT / "cbf_rl_policy_mission_v1.json")
    baseline = ProximityCbfRlPolicy(
        goal_gain=policy.goal_gain, avoidance_gain=0.0,
        avoidance_radius_m=policy.avoidance_radius_m,
        avoidance_goal_taper_m=policy.avoidance_goal_taper_m,
    )
    scenario = next(s for s in evaluation_scenarios() if s.name == SCENARIO)
    published = json.loads((ROOT / "docs/benchmarks/cbf-rl/mission-v1.json").read_text())

    panels = []
    for title, pol, key in (("mission_v1 + CBF filter", policy, "learned"),
                            ("goal-only baseline + CBF filter", baseline, "goal_only_baseline")):
        run, frames = record(pol, scenario)
        expected = next(r for r in published[key]["scenario_results"] if r["scenario"] == SCENARIO)
        assert run["steps"] == expected["steps"] == len(frames), (key, run["steps"], expected["steps"])
        assert math.isclose(run["minimum_distance_m"], expected["minimum_distance_m"], abs_tol=1e-6), key
        panels.append((title, run, frames))

    plt.rcParams.update({"font.size": 11, "text.color": "#e6edf3", "axes.edgecolor": "#30363d"})
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 5.4), dpi=80, facecolor="#0d1117")
    colors = {"UAV-01": "#4493f8", "UAV-02": "#f0883e"}
    artists = []
    for ax, (title, run, frames) in zip(axes, panels):
        ax.set_facecolor("#0d1117")
        ax.set(xlim=(-10, 10), ylim=(-10, 10), aspect="equal", xticks=[], yticks=[])
        ax.set_title(title, color="#e6edf3", fontsize=13, pad=10)
        for d in DRONE_IDS:
            gx, gy = scenario.goals[d][:2]
            ax.plot(gx, gy, "x", color=colors[d], ms=10, mew=2)
        trails = {d: ax.plot([], [], color=colors[d], lw=1.5, alpha=0.6)[0] for d in DRONE_IDS}
        dots = {d: ax.plot([], [], "o", color=colors[d], ms=9)[0] for d in DRONE_IDS}
        link, = ax.plot([], [], ":", color="#8b949e", lw=1)
        status = ax.text(0.5, -0.08, "", transform=ax.transAxes, ha="center", va="top", fontsize=11)
        artists.append((frames, run, trails, dots, link, status))
    fig.text(0.5, 0.015, "Point-mass benchmark, perpendicular crossing. x = goal. 4x speed. Not PX4 dynamics.",
             ha="center", color="#8b949e", fontsize=10)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.9, bottom=0.2, wspace=0.08)

    def draw(i):
        step = min(i * STRIDE, STEPS_SHOWN - 1)
        for frames, run, trails, dots, link, status in artists:
            k = min(step, len(frames) - 1)
            f = frames[k]
            for d in DRONE_IDS:
                xs, ys = zip(*(fr["positions"][d] for fr in frames[:k + 1]))
                trails[d].set_data(xs, ys)
                dots[d].set_data([xs[-1]], [ys[-1]])
            (ax_, ay), (bx, by) = f["positions"]["UAV-01"], f["positions"]["UAV-02"]
            link.set_data([ax_, bx], [ay, by])
            if step >= len(frames) - 1 and run["success"]:
                text, color = f"both at goal at {len(frames) * DT_S:.1f} s", "#3fb950"
            elif step >= len(frames) - 1:
                text, color = f"time limit {len(frames) * DT_S:.0f} s: goals not reached", "#f85149"
            elif f["holding"]:
                text, color = "CBF holds: drones stopped", "#f85149"
            elif f["intervening"]:
                text, color = "CBF is changing the command", "#d29922"
            else:
                text, color = "policy command passes unchanged", "#8b949e"
            dist = math.dist((ax_, ay), (bx, by))
            status.set_text(f"t = {(k + 1) * DT_S:4.1f} s   distance {dist:4.1f} m\n{text}")
            status.set_color(color)

    out = ROOT / "docs/assets/cbf-crossing.gif"
    anim = FuncAnimation(fig, draw, frames=STEPS_SHOWN // STRIDE + FPS * 2)  # hold the end for 2 s
    anim.save(out, writer=PillowWriter(fps=FPS))
    print(f"wrote {out.relative_to(ROOT)}")
    for title, run, _ in panels:
        print(f"{title}: success={run['success']} steps={run['steps']} "
              f"min distance={run['minimum_distance_m']:.2f} m holds={run['hold_frames']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
