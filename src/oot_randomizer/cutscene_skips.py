"""Event-flow edits that redirect a cutscene so it never plays.

Each helper walks the action chain of one entry point and points the event before a cutscene straight
at the event after it. The rewritten file keeps every event and entry point; only the `next` index of
the redirected event changes. evfl re-lays out the file on write, so the byte size can shift slightly.

`OpeningEvent` has two intro entry points. `Opening_LoadingKokiriForest` starts with the intro movie
(Dm_Kokiri_0000). `Opening_Introduction` runs the wake-up sequence, which ends with the wake-up demo
(Dm_Kokiri_0030) followed by a skip check (Event23). `skip_intro_cutscene` follows ootrr's intro skip:
the movie entry is bypassed, the scene transition is replaced by a chain of `HavePlayedEvent.<name> = true`
writes that lead to the check's fresh-play case, and the BGM suspend switches are forced to their case 0 so
the music restarts. Any structure mismatch raises `ValueError` rather than producing a broken flow.
"""

from __future__ import annotations

import io

from .byml7 import dump_byml7, parse_byml7

INTRO_EVENT_FLOW = "OpeningEvent.bfevfl.zs"
INTRO_ENTRY_POINT = "Opening_Introduction"
# Sets the time to 6 AM and sits right before the intro staging. Its `next` is redirected.
INTRO_SETUP_EVENT = "Event9"
INTRO_SKIP_SWITCH = "Event23"
INTRO_SKIP_QUERY = "EventQueryIsEventSkipedMostRecent"
INTRO_SKIP_CASE = 1
INTRO_DEMO_EVENT = "Dm_Kokiri_0030"
INTRO_MOVIE_EVENT = "Dm_Kokiri_0000"
INTRO_MOVIE_ENTRY_POINT = "Opening_LoadingKokiriForest"
INTRO_GAME_DATA_ACTOR = "GameDataActor"
INTRO_GAME_DATA_ACTION = "EventTriggerSetGameDataBool"
INTRO_BGM_QUERY = "EventQueryIsInGameBgmSuspend"
INTRO_PLAYED_PREFIX = "HavePlayedEvent."
INTRO_FLAG_EVENT_PREFIX = "EventIntroSkip"


def unlink_transition(data: bytes, entry_point_name: str, demo_event: str) -> bytes:
    """Unlink the EventTransition to `demo_event` from the chain of `entry_point_name`.

    Returns `data` unchanged when the transition is not in the chain.
    """
    from evfl import EventFlow
    from evfl.event import ActionEvent
    from evfl.util import make_index

    flow = EventFlow()
    flow.read(data)
    chart = flow.flowchart
    entry = next((e for e in chart.entry_points if e.name == entry_point_name), None)
    if entry is None or entry.main_event.v is None:
        raise ValueError(f"entry point {entry_point_name!r} not found in event flow")

    prev = None
    event = entry.main_event.v
    seen: set[int] = set()
    while event is not None and id(event) not in seen:
        seen.add(id(event))
        body = event.data
        if not isinstance(body, ActionEvent):
            break
        params = body.params.data if body.params else {}
        if str(body.actor_action.v) == "EventTransition" and params.get("EventName") == demo_event:
            if prev is None:
                raise ValueError(f"{demo_event} is the first event of {entry_point_name!r}")
            prev.data.nxt = make_index(body.nxt.v)
            out = io.BytesIO()
            flow.write(out)
            return out.getvalue()
        prev, event = event, body.nxt.v
    return data


def _action_name(event) -> str:
    return str(event.data.actor_action.v)


def _event_name(event) -> str | None:
    params = event.data.params.data if event.data.params else {}
    return params.get("EventName")


def _transition(flow, name: str):
    """Return the single EventTransition to `name` in the flow."""
    from evfl.event import ActionEvent

    matches = [
        e
        for e in flow.flowchart.events
        if isinstance(e.data, ActionEvent)
        and _action_name(e) == "EventTransition"
        and _event_name(e) == name
    ]
    if len(matches) != 1:
        raise ValueError(
            f"expected exactly one EventTransition to {name!r}, found {len(matches)}"
        )
    return matches[0]


def _next_of(event):
    from evfl.event import ActionEvent

    if not isinstance(event.data, ActionEvent):
        raise ValueError(f"{event.name} is not an action event")
    if event.data.nxt.v is None:
        raise ValueError(f"{event.name} has no next event")
    return event.data.nxt.v


def _case_of(switch, value: int):
    case = switch.data.cases.get(value)
    if case is None or case.v is None:
        raise ValueError(f"{switch.name} has no case {value}")
    return case.v


def _flag_slot(flow):
    """Return (actor, action) for EventTriggerSetGameDataBool, appending a GameDataActor if absent.

    Mirrors ootrr's `flag_slot`: the new actor copies `params`, `argument_entry_point` from the
    first actor in the flow.
    """
    from evfl.actor import Actor
    from evfl.common import ActorIdentifier, StringHolder

    actors = flow.flowchart.actors
    for actor in actors:
        if actor.identifier.name == INTRO_GAME_DATA_ACTOR:
            for index, action in enumerate(actor.actions):
                if action.v == INTRO_GAME_DATA_ACTION:
                    return actor, index
    base = actors[0]
    actor = Actor()
    actor.identifier = ActorIdentifier()
    actor.identifier.name = INTRO_GAME_DATA_ACTOR
    actor.actions = [StringHolder(INTRO_GAME_DATA_ACTION)]
    actor.params = base.params
    actor.argument_entry_point = base.argument_entry_point
    actors.append(actor)
    return actor, 0


def _flag_event(flow, slot, name: str, next_event, index: int):
    """Append an action that writes `HavePlayedEvent.<name> = true`, then continues to `next_event`."""
    from evfl.container import Container
    from evfl.event import ActionEvent, Event
    from evfl.util import make_index, make_rindex

    actor, action_index = slot
    params = Container()
    params.data = {
        "Index": -1,
        "GameDataName": f"{INTRO_PLAYED_PREFIX}{name}",
        "Value": True,
    }
    body = ActionEvent()
    body.actor = make_rindex(actor)
    body.actor_action = make_rindex(actor.actions[action_index])
    body.params = params
    body.nxt = make_index(next_event)
    event = Event()
    event.name = f"{INTRO_FLAG_EVENT_PREFIX}{index}"
    event.data = body
    flow.flowchart.events.append(event)
    return event


def skip_intro_cutscene(data: bytes) -> bytes:
    """Skip the intro movie and wake-up demo the way ootrr does (movie on, scene on).

    Movie: the `Opening_LoadingKokiriForest` entry starts at the movie transition's `next`.
    Scene: the single caller of the wake-up demo transition is re-pointed to a chain of
    `HavePlayedEvent.<name> = true` writes that ends at the skip-check's fresh-play case. Every BGM
    suspend switch is forced to case 0 so the music restarts. Structure mismatches raise ValueError.
    """

    from evfl import EventFlow
    from evfl.event import ActionEvent, SwitchEvent
    from evfl.util import make_index

    flow = EventFlow()
    flow.read(data)
    chart = flow.flowchart

    # Scene skip.
    scene = _transition(flow, INTRO_DEMO_EVENT)
    skip_check = _next_of(scene)
    if (
        not isinstance(skip_check.data, SwitchEvent)
        or str(skip_check.data.actor_query.v) != INTRO_SKIP_QUERY
    ):
        raise ValueError(f"{INTRO_DEMO_EVENT} does not lead to {INTRO_SKIP_QUERY}")
    fresh = _case_of(skip_check, 0)

    callers = [
        e
        for e in chart.events
        if isinstance(e.data, ActionEvent) and e.data.nxt.v is scene
    ]
    referenced = [e for e in chart.entry_points if e.main_event.v is scene]
    if len(callers) != 1 or referenced:
        raise ValueError(
            f"expected one caller and no entry point for {INTRO_DEMO_EVENT}"
        )
    caller = callers[0]

    slot = _flag_slot(flow)
    # Chain is caller -> [movie flag] -> scene flag -> fresh, matching ootrr's order.
    head = fresh
    for index, name in reversed(list(enumerate([INTRO_MOVIE_EVENT, INTRO_DEMO_EVENT]))):
        head = _flag_event(flow, slot, name, head, index)
    caller.data.nxt = make_index(head)

    # Movie skip.
    movie = _transition(flow, INTRO_MOVIE_EVENT)
    entries = [e for e in chart.entry_points if e.main_event.v is movie]
    if len(entries) != 1:
        raise ValueError(
            f"expected one entry point starting at {INTRO_MOVIE_EVENT}, found {len(entries)}"
        )
    entries[0].main_event.v = _next_of(movie)

    # BGM suspend switches take their case 0 path on the skip, restarting the music.
    for e in chart.events:
        if (
            isinstance(e.data, SwitchEvent)
            and str(e.data.actor_query.v) == INTRO_BGM_QUERY
        ):
            default = _case_of(e, 0)
            for case in e.data.cases.values():
                case.v = default

    out = io.BytesIO()
    flow.write(out)
    return out.getvalue()


SKIP_CUTSCENE_MODES = ("off", "story", "all")
SKIP_LOCK_FILE = "DisableSkip.engine__event__SkipSetting.bgyml"
SKIP_LOCK_KEY = "IsDisableSkip"
SKIP_LOCK_COMPONENT = "SkipSetting"
# The two event lists that carry the lock for the opening movie and the first credits movie.
STORY_SKIP_LISTS = (
    "Dm_Kokiri_0000.engine__event__EventSettingComponentList.bgyml",
    "Dm_StaffCredit_0005.engine__event__EventSettingComponentList.bgyml",
)


def unlock_all_cutscenes(data: bytes) -> bytes:
    """Clear the global skip lock so every cutscene can be skipped with the skip button."""
    obj = parse_byml7(data)
    if obj.get(SKIP_LOCK_KEY) is not True:
        raise ValueError(f"{SKIP_LOCK_FILE} does not set {SKIP_LOCK_KEY} to true")
    obj[SKIP_LOCK_KEY] = False
    return dump_byml7(obj)


def unlock_story_cutscenes(data: bytes) -> bytes:
    """Drop the SkipSetting component from an event list, leaving the other components alone."""
    obj = parse_byml7(data)
    components = obj.get("Components")
    ref = components.get(SKIP_LOCK_COMPONENT) if isinstance(components, dict) else None
    if not isinstance(ref, str) or not ref.endswith(SKIP_LOCK_FILE):
        raise ValueError(f"event list does not use {SKIP_LOCK_FILE} as its {SKIP_LOCK_COMPONENT}")
    del components[SKIP_LOCK_COMPONENT]
    return dump_byml7(obj)
