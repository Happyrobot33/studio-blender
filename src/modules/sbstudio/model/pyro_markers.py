from dataclasses import asdict, dataclass, field
from json import dumps, loads

import logging
from typing import Any, TypeVar

import bpy

__all__ = (
    "PyroMarkers",
    "PyroPayload",
    "PYRO_COLOR_FIELDS",
    "PYRO_COLOR_DEFAULTS",
)

RGBColor = tuple[float, float, float]

PYRO_COLOR_FIELDS: tuple[str, ...] = (
    "primary_color",
    "secondary_color",
    "tertiary_color",
    "quaternary_color",
    "quinary_color",
    "senary_color",
)
"""Names of the color fields of a pyro effect, in order."""

PYRO_COLOR_DEFAULTS: dict[str, RGBColor] = {
    name: (1.0, 1.0, 1.0) if name == "primary_color" else (0.0, 0.0, 0.0)
    for name in PYRO_COLOR_FIELDS
}
"""Default value of each pyro color field: white primary, black for the rest."""


def _parse_color(value: Any, default: RGBColor) -> RGBColor:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            return tuple(float(c) for c in value[:3])  # type: ignore
        except (TypeError, ValueError):
            pass
    return default

C = TypeVar("C", bound="PyroMarkers")


@dataclass
class PyroPayload:
    """Properties of a pyro payload that we store and use."""

    name: str
    """Name of the pyro effect to trigger."""

    duration: float = 30
    """The overall duration of the pyro effect, in seconds."""

    prefire_time: float = 0
    """Time needed for the pyro payload to show up after ignition, in seconds."""

    def as_api_dict(self) -> dict[str, Any]:
        """Returns the pyro payload as a dictionary compatible with the Skybrush API."""
        return {
            "name": self.name,
            "duration": self.duration,
            "prefireTime": self.prefire_time
        }


@dataclass
class PyroMarker:
    """Descriptor of a single pyro trigger event
    on a specific drone's specific pyro channel.

    So far we assume that one channel can be used only once for pyro triggering."""

    channel: int
    """The frame number of the trigger event."""
    #frame: int

    pitch: int
    yaw: int
    roll: int

    primary_color: RGBColor
    """Primary color (R, G, B) with values from 0 to 1."""

    secondary_color: RGBColor
    """Secondary color (R, G, B) with values from 0 to 1."""

    tertiary_color: RGBColor
    """Tertiary color (R, G, B) with values from 0 to 1."""

    quaternary_color: RGBColor
    """Quaternary color (R, G, B) with values from 0 to 1."""

    quinary_color: RGBColor
    """Quinary color (R, G, B) with values from 0 to 1."""

    senary_color: RGBColor
    """Senary color (R, G, B) with values from 0 to 1."""

    volume: float
    """Volume level from 0 to 1."""

    payload: PyroPayload
    """Properties of the pyro payload attached."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]):
        payload = data.get("payload")
        if payload is None:
            raise ValueError("payload field is missing")
        channel = data.get("channel")
        if channel is None:
            raise ValueError("channel field is missing")
        
        pitch = data.get("pitch", 0)
        yaw = data.get("yaw", 0)
        roll = data.get("roll", 0)
        
        # Older data has only primary and secondary colors; the rest
        # fall back to their defaults
        colors = {
            name: _parse_color(data.get(name), default)
            for name, default in PYRO_COLOR_DEFAULTS.items()
        }

        volume = float(data.get("volume", 1.0))

        return cls(payload=PyroPayload(**payload), channel=int(channel), pitch=int(pitch), yaw=int(yaw), roll=int(roll), volume=volume, **colors)

    @property
    def colors(self) -> tuple[RGBColor, ...]:
        """All colors of the effect, in the order of PYRO_COLOR_FIELDS."""
        return tuple(getattr(self, name) for name in PYRO_COLOR_FIELDS)

    def is_active_at_frame(self, frame: int, fps: float) -> bool:
        return False
        """Returns whether the pyro is active at the given frame"""
        if self.frame <= frame <= self.frame + self.payload.duration * fps:
            return True

        return False


@dataclass
class PyroMarkers:
    """Pyro marker list for a single drone.

    We assume that each pyro channel contains only a single pyro event."""

    markers: dict[int, PyroMarker] = field(default_factory=dict)
    """The list of pyro trigger markers, indexed by the frame"""

    @classmethod
    def from_dict(cls, data: dict[int, PyroMarker]):
        """Creates a pyro markers object from its dictionary representation."""
        return cls(markers=data)

    @classmethod
    def from_str(cls, data: str):
        """Creates a pyro markers object from its string representation."""
        return cls(
            markers={
                int(frame): PyroMarker.from_dict(marker)
                for frame, marker in loads(data).items()
            }
            if data
            else {}
        )

    def as_dict(self) -> dict[int, Any]:
        """Returns the pyro trigger event markers stored for a single drone
        as a dictionary."""
        return {
            int(frame): asdict(marker)
            for frame, marker in sorted(self.markers.items())
        }

    def as_api_dict(self, fps: int, ndigits: int = 3) -> dict[str, Any]:
        """Returns the pyro trigger event markers stored for a single drone
        as a dictionary compatible with the Skybrush API."""
        items = sorted(self.markers.items())
        keys = sorted(self.markers.keys())

        #check if we dont have any markers
        if len(items) == 0:
            return {"version": 1, "events": [], "payloads": {}}

        #we are gonna do something EXTREMELY stupid here
        #essentially, we are going to act like we only have one entire pyro event
        #BUT in the payload key name, we will store a entire json string

        actual_events = [
            #time, channel, pitch, yaw, roll, primary_color, secondary_color, volume, prefire time, duration, tertiary_color, quaternary_color, quinary_color, senary_color
            #(the new colors are appended at the end so that the positions of the older fields stay the same)
            [round(frame / fps, ndigits=ndigits), self.markers[frame].channel, self.markers[frame].pitch, self.markers[frame].yaw, self.markers[frame].roll, self.markers[frame].primary_color, self.markers[frame].secondary_color, round(self.markers[frame].volume, ndigits=ndigits), round(self.markers[frame].payload.prefire_time, ndigits=ndigits), round(self.markers[frame].payload.duration, ndigits=ndigits), self.markers[frame].tertiary_color, self.markers[frame].quaternary_color, self.markers[frame].quinary_color, self.markers[frame].senary_color]
            for frame in keys
        ]

        keys = keys[:1]
        events = [
            #frame is stored in the key
            [0, 1, str(1)]
        ]
        payloads = {
            str(1): {
                "name": str(actual_events),
                "prefireTime": 0.0,
                "duration": 30.0
            }
        }
        final = {"version": 1, "events": events, "payloads": payloads}
        print(final)

        return final

    def as_str(self) -> str:
        """Returns the JSON string representation of pyro trigger event markers
        stored for a single drone."""
        return dumps(self.as_dict())

    def shift_time_in_place(self: C, frame_delta: int) -> C:
        """Shifts all timestamps of the pyro markers in-place.

        Parameters:
            frame_delta: the frame delta to add to the frame of each event
        """
        return self
        for marker in self.markers.values():
            marker.frame += frame_delta
        return self
