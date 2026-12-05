import asyncio

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

import hue_common
import hue_mcp
from fake_bridge import FakeBridge
from hue import color_to_xy
from hue_scenes import LightSetting, scene_action, snapshot_action


def call(fake, tool, **args):
    hue_common._bridge = fake.bridge()

    async def go():
        async with Client(hue_mcp.mcp) as client:
            return (await client.call_tool(tool, args)).content[0].text

    return asyncio.run(go())


def test_snapshot_action_uses_ct_when_valid():
    light = {
        "on": {"on": True},
        "dimming": {"brightness": 40.0},
        "color_temperature": {"mirek": 366, "mirek_valid": True},
        "color": {"xy": {"x": 0.4, "y": 0.4}},
    }
    assert snapshot_action(light) == {
        "on": {"on": True},
        "dimming": {"brightness": 40.0},
        "color_temperature": {"mirek": 366},
    }


def test_snapshot_action_off():
    assert snapshot_action({"on": {"on": False}}) == {"on": {"on": False}}


def test_scene_action_colour_needs_capable_light():
    with pytest.raises(ToolError, match="Bedside can't do colour"):
        scene_action({"metadata": {"name": "Bedside"}, "on": {"on": False}}, LightSetting(light="bedside", color="red"))


def test_activate_scene_dynamic_with_speed_and_fade():
    fake = FakeBridge()
    out = call(fake, "activate_scene", name="read", dynamic=True, speed=0.3, brightness=60, fade_seconds=10)
    assert out == "Read is on in Living room (dynamic, 60%, over 10 s)"
    assert fake.puts == [
        ("scene", "s2", {"speed": 0.3}),
        ("scene", "s2", {"recall": {"action": "dynamic_palette", "dimming": {"brightness": 60.0}, "duration": 10000}}),
    ]


def test_create_scene_snapshot():
    fake = FakeBridge()
    assert (
        call(fake, "create_scene", name="Cozy", room="living room")
        == "Created scene 'Cozy' in Living room (2 lights, saved as they are now)"
    )
    rtype, body = fake.posts[0]
    assert rtype == "scene" and body["metadata"] == {"name": "Cozy"}
    assert body["group"] == {"rid": "r1", "rtype": "room"}
    assert [a["target"]["rid"] for a in body["actions"]] == ["l1", "l2"]


def test_create_scene_described_unlisted_lights_off():
    fake = FakeBridge()
    call(
        fake,
        "create_scene",
        name="Movie",
        room="living room",
        lights=[{"light": "floor lamp", "brightness": 20, "color": "purple"}],
    )
    actions = {a["target"]["rid"]: a["action"] for a in fake.posts[0][1]["actions"]}
    assert actions["l1"]["dimming"] == {"brightness": 20.0} and "color" in actions["l1"]
    assert actions["l2"] == {"on": {"on": False}}


def test_create_scene_duplicate():
    with pytest.raises(ToolError, match="already has a scene called 'Relax'. Use update_scene"):
        call(FakeBridge(), "create_scene", name="relax", room="living room")


def test_create_scene_name_length():
    with pytest.raises(ToolError, match="1–32 characters"):
        call(FakeBridge(), "create_scene", name="x" * 33, room="living room")


def test_update_scene_rename_and_save_current():
    fake = FakeBridge()
    assert (
        call(fake, "update_scene", name="read", room="living room", new_name="Reading", save_current=True)
        == "Updated scene 'Read' in Living room (renamed to 'Reading', lights replaced)"
    )
    rtype, rid, body = fake.puts[0]
    assert (rtype, rid) == ("scene", "s2") and body["metadata"] == {"name": "Reading"} and len(body["actions"]) == 2


def test_update_scene_nothing():
    with pytest.raises(ToolError, match="Nothing to change"):
        call(FakeBridge(), "update_scene", name="read", room="living room")


def test_delete_scene():
    fake = FakeBridge()
    assert call(fake, "delete_scene", name="relax", room="bedroom") == "Deleted scene 'Relax' from Bedroom"
    assert fake.deletes == [("scene", "s3")]


RED, BLUE = {"x": 0.68, "y": 0.31}, {"x": 0.15, "y": 0.06}


def test_snapshot_action_keeps_a_gradient():
    light = {
        "on": {"on": True},
        "dimming": {"brightness": 70.0},
        "color_temperature": {"mirek": None, "mirek_valid": False},
        "color": {"xy": RED},
        "gradient": {
            "points": [{"color": {"xy": RED}}, {"color": {"xy": BLUE}}],
            "mode": "interpolated_palette",
            "points_capable": 5,
            "pixel_count": 24,
        },
    }
    assert snapshot_action(light) == {
        "on": {"on": True},
        "dimming": {"brightness": 70.0},
        "gradient": {"points": [{"color": {"xy": RED}}, {"color": {"xy": BLUE}}], "mode": "interpolated_palette"},
    }


def test_snapshot_action_gradient_light_showing_one_colour():
    light = {"on": {"on": True}, "color": {"xy": BLUE}, "gradient": {"points": [], "points_capable": 5}}
    assert snapshot_action(light) == {"on": {"on": True}, "color": {"xy": BLUE}}


def test_create_scene_described_gradient():
    fake = FakeBridge()
    fake.data["light"][0]["gradient"] = {"points_capable": 5, "points": []}
    call(
        fake,
        "create_scene",
        name="Embers",
        room="living room",
        lights=[{"light": "floor lamp", "brightness": 70, "gradient": ["red", "orange", "#ffd000"]}],
    )
    action = fake.posts[0][1]["actions"][0]["action"]
    assert len(action["gradient"]["points"]) == 3 and "color" not in action
    assert action["dimming"] == {"brightness": 70.0}


def test_scene_gradient_not_capable():
    with pytest.raises(ToolError, match="Ceiling can't do gradients"):
        call(
            FakeBridge(),
            "create_scene",
            name="Embers",
            room="living room",
            lights=[{"light": "ceiling", "gradient": ["red", "blue"]}],
        )


def test_scene_gradient_too_many_colours():
    fake = FakeBridge()
    fake.data["light"][0]["gradient"] = {"points_capable": 5, "points": []}
    with pytest.raises(ToolError, match="Floor lamp takes 2–5 gradient colours"):
        call(
            fake,
            "create_scene",
            name="Embers",
            room="living room",
            lights=[{"light": "floor lamp", "gradient": ["red"] * 6}],
        )


def test_scene_gradient_with_colour():
    fake = FakeBridge()
    fake.data["light"][0]["gradient"] = {"points_capable": 5, "points": []}
    with pytest.raises(ToolError, match="give a gradient or a single colour"):
        call(
            fake,
            "create_scene",
            name="Embers",
            room="living room",
            lights=[{"light": "floor lamp", "color": "red", "gradient": ["red", "blue"]}],
        )


def _gradient_light(**extra):
    return {
        "metadata": {"name": "Strip"},
        "on": {"on": True},
        "color": {"xy": {"x": 0.4, "y": 0.4}},
        "gradient": {
            "points": [],
            "points_capable": 5,
            "mode_values": ["interpolated_palette", "interpolated_palette_mirrored", "random_pixelated"],
        },
        **extra,
    }


def test_scene_action_gradient():
    action = scene_action(
        _gradient_light(),
        LightSetting(
            light="strip", brightness=40, gradient=["red", "#ff8000", "yellow"], gradient_mode="random_pixelated"
        ),
    )
    assert action["dimming"] == {"brightness": 40.0} and "color" not in action
    assert action["gradient"]["mode"] == "random_pixelated"
    assert [p["color"]["xy"] for p in action["gradient"]["points"]] == [
        color_to_xy("red"),
        color_to_xy("#ff8000"),
        color_to_xy("yellow"),
    ]


def test_scene_action_gradient_keeps_effect():
    action = scene_action(_gradient_light(), LightSetting(light="strip", gradient=["red", "blue"], effect="sparkle"))
    assert "mode" not in action["gradient"] and action["effects_v2"] == {"action": {"effect": "sparkle"}}


def test_scene_action_gradient_mode_needs_gradient():
    with pytest.raises(ToolError, match="gradient_mode needs gradient colours"):
        scene_action(_gradient_light(), LightSetting(light="strip", color="red", gradient_mode="random_pixelated"))


def test_scene_action_gradient_mode_not_supported():
    light = _gradient_light()
    light["gradient"]["mode_values"] = ["interpolated_palette"]
    with pytest.raises(ToolError, match="can't do gradient mode random_pixelated"):
        scene_action(light, LightSetting(light="strip", gradient=["red", "blue"], gradient_mode="random_pixelated"))


def test_update_scene_gradient_on_plain_light_is_refused():
    fake = FakeBridge()
    with pytest.raises(ToolError, match="Ceiling can't do gradients"):
        call(
            fake,
            "update_scene",
            name="read",
            room="living room",
            lights=[{"light": "ceiling", "gradient": ["red", "blue"]}],
        )
    assert fake.puts == []


def test_update_scene_save_current_keeps_gradient():
    fake = FakeBridge()
    points = [{"color": {"xy": {"x": 0.6, "y": 0.3}}}, {"color": {"xy": {"x": 0.2, "y": 0.1}}}]
    lamp = fake.data["light"][0]
    lamp["color_temperature"]["mirek_valid"] = False
    lamp["gradient"] = {"points_capable": 5, "points": points, "mode": "interpolated_palette"}
    call(fake, "update_scene", name="read", room="living room", save_current=True)
    actions = {a["target"]["rid"]: a["action"] for a in fake.puts[0][2]["actions"]}
    assert actions["l1"]["gradient"] == {"points": points, "mode": "interpolated_palette"}
