from dataclasses import dataclass
from typing import Callable, Iterable


ACTS = (
    "eat",
    "drink",
    "sleep",
    "rest",
    "explore",
    "gather",
    "build",
    "socialize",
    "approach",
    "bond",
    "reproduce",
    "protect",
    "escape",
    "fight",
    "steal",
)


@dataclass(frozen=True)
class ActionValidation:
    allowed: bool
    reason: str = ""


@dataclass(frozen=True)
class ActionSpec:
    name: str
    capabilities: tuple[str, ...]
    preconditions: tuple[Callable[..., ActionValidation], ...] = ()
    description: str = ""


class ActionRegistry:
    def __init__(self, specs: Iterable[ActionSpec] = ()) -> None:
        self._specs = {spec.name: spec for spec in specs}

    def register(self, spec: ActionSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"Action already registered: {spec.name}")
        self._specs[spec.name] = spec

    def names(self) -> tuple[str, ...]:
        return tuple(self._specs)

    def get(self, name: str) -> ActionSpec | None:
        return self._specs.get(name)

    def validate(self, world, human, name: str) -> ActionValidation:
        spec = self._specs.get(name)
        if spec is None:
            return ActionValidation(False, f"Unknown action: {name}")
        for condition in spec.preconditions:
            result = condition(world, human)
            if not result.allowed:
                return result
        return ActionValidation(True)


def _requires_near_person(world, human):
    nearby = world.near(human)
    if nearby is None:
        return ActionValidation(False, "No nearby person")
    x, y = human["pos"]
    ox, oy = nearby["pos"]
    if abs(ox - x) + abs(oy - y) > 2:
        return ActionValidation(False, "Moving toward nearby person")
    return ActionValidation(True)


def _requires_safe_build_site(world, human):
    x, y = human["pos"]
    if world.terrain[y, x] not in (0, 2):
        return ActionValidation(False, "Build site is rock or invalid terrain")
    if world.water[y, x] > 0.04:
        return ActionValidation(False, "Build site is flooded")
    if world.fire[y, x] >= 0.1:
        return ActionValidation(False, "Build site is on fire")
    if world.buildings[y, x]:
        return ActionValidation(False, "A shelter already exists at this site")
    return ActionValidation(True)


def _requires_reproduction_context(world, human):
    nearby = world.near(human)
    if nearby is None:
        return ActionValidation(False, "No nearby person")
    x, y = human["pos"]
    ox, oy = nearby["pos"]
    if abs(ox - x) + abs(oy - y) > 2:
        return ActionValidation(False, "Partner is not close enough")
    if human["age"] < 18 or nearby["age"] < 18:
        return ActionValidation(False, "Both people must be adults")
    if human["sex"] == nearby["sex"]:
        return ActionValidation(False, "Reproduction requires different sexes")
    if world.kin(human, nearby):
        return ActionValidation(False, "Reproduction partners are kin")
    mine = world.rel(human, nearby)
    theirs = world.rel(nearby, human)
    if min(mine["attraction"], theirs["attraction"]) <= 25:
        return ActionValidation(False, "Mutual attraction is insufficient")
    if any(
        person["health"] <= 60
        or person["hunger"] >= 60
        or person["age"] >= 48
        or person["pregnant"]
        or person["cool"]
        for person in (human, nearby)
    ):
        return ActionValidation(False, "A person is not ready to reproduce")
    return ActionValidation(True)


def _requires_storable_food(world, human):
    nearby = world.near(human)
    if nearby is None:
        return ActionValidation(False, "No target person")
    x, y = human["pos"]
    ox, oy = nearby["pos"]
    if abs(ox - x) + abs(oy - y) > 2:
        return ActionValidation(False, "Target is not close enough")
    if nearby["food_store"] < 1:
        return ActionValidation(False, "Target has no stored food")
    if human["greed"] <= 0.6:
        return ActionValidation(False, "Greed is too low")
    if human["hunger"] <= 30:
        return ActionValidation(False, "Hunger is too low")
    return ActionValidation(True)


def build_default_registry() -> ActionRegistry:
    specs = [
        ActionSpec("eat", ("survival",), description="Consume local or stored food."),
        ActionSpec("drink", ("survival",), description="Consume water or search for water."),
        ActionSpec("sleep", ("recovery",), description="Recover energy during a sleep cycle."),
        ActionSpec("rest", ("recovery",), description="Take a short recovery break."),
        ActionSpec("explore", ("movement", "curiosity"), description="Move to a free location."),
        ActionSpec("gather", ("movement", "resource_access"), description="Collect nearby food."),
        ActionSpec(
            "build",
            ("construction", "terrain_access"),
            (_requires_safe_build_site,),
            "Repeatedly construct a shelter.",
        ),
        ActionSpec("socialize", ("social", "language"), (_requires_near_person,), "Interact with a nearby person."),
        ActionSpec("approach", ("social", "movement"), (_requires_near_person,), "Approach another person."),
        ActionSpec("bond", ("social", "attachment"), (_requires_near_person,), "Strengthen a social bond."),
        ActionSpec(
            "reproduce",
            ("social", "adult", "fertility"),
            (_requires_reproduction_context,),
            "Begin a mutually acceptable reproduction cycle.",
        ),
        ActionSpec("protect", ("social", "care"), (_requires_near_person,), "Protect or support a nearby child."),
        ActionSpec("escape", ("survival", "mobility"), description="Move away from local danger."),
        ActionSpec("fight", ("conflict", "physical"), (_requires_near_person,), "Physically attack a nearby person."),
        ActionSpec(
            "steal",
            ("theft", "social"),
            (_requires_storable_food,),
            "Attempt to take another person's stored food.",
        ),
    ]
    return ActionRegistry(specs)
