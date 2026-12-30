import numpy as np


def initialize_physiology(human):
    human.setdefault("sleep_debt", 0.0)
    human.setdefault("body_temp", 37.0)
    human.setdefault("injuries", {})
    human.setdefault("infection", 0.0)
    human.setdefault("immune", 70.0)
    human.setdefault("strength", float(human["genes"].get("strength", 0.5)))
    human.setdefault("endurance", float(human["genes"].get("resilience", 0.5)))


def update_physiology(world, human):
    initialize_physiology(human)
    x, y = human["pos"]
    local_temp = float(world.air_temp[y, x])

    if human["action"] == "sleep":
        human["sleep_debt"] = max(0.0, human["sleep_debt"] - 12.0)
    elif human["action"] == "rest":
        human["sleep_debt"] = max(0.0, human["sleep_debt"] - 5.0)
    else:
        human["sleep_debt"] = min(100.0, human["sleep_debt"] + 0.35)

    target_temp = 37.0 + np.clip((local_temp - 24.0) * 0.018, -2.5, 2.5)
    human["body_temp"] = float(np.clip(human["body_temp"] * 0.96 + target_temp * 0.04, 30.0, 42.0))
    hypothermia = max(0.0, 35.5 - human["body_temp"])
    hyperthermia = max(0.0, human["body_temp"] - 38.5)

    human["immune"] = float(np.clip(human["immune"] - 0.02 * human["infection"] + 0.03, 0.0, 100.0))
    if world.weather == "disease":
        human["infection"] = float(min(100.0, human["infection"] + 0.18 * (1.0 - human["endurance"])))
    else:
        human["infection"] = float(max(0.0, human["infection"] - 0.04))

    injury_penalty = sum(injury["severity"] for injury in human["injuries"].values())
    harm = hypothermia * 0.12 + hyperthermia * 0.18 + human["infection"] * 0.012 + injury_penalty * 0.04
    human["health"] = float(max(0.0, human["health"] - harm))
    human["energy"] = float(max(0.0, human["energy"] - human["sleep_debt"] * 0.004))

    if human["sleep_debt"] > 60:
        human["stress"] = float(min(100.0, human["stress"] + 0.5))
    for name, injury in list(human["injuries"].items()):
        injury["days"] += 1.0
        injury["severity"] = max(0.0, injury["severity"] - 0.006 * human["immune"] / 70.0)
        if injury["severity"] <= 0.02:
            human["injuries"].pop(name, None)


def apply_injury(human, name, severity):
    initialize_physiology(human)
    existing = human["injuries"].get(name)
    if existing:
        existing["severity"] = min(100.0, existing["severity"] + severity)
    else:
        human["injuries"][name] = {"severity": min(100.0, severity), "days": 0.0}
