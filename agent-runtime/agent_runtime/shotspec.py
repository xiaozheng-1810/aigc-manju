"""ShotSpec 强类型（R3-1）：封闭枚举，模型输出先过 Pydantic 再进求解器/判据。"""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class ShotSize(str, Enum):
    ELS = "ELS"; LS = "LS"; FS = "FS"; MS = "MS"; MCU = "MCU"; CU = "CU"; ECU = "ECU"


class Camera(str, Enum):
    CAM1 = "CAM1"; CAM2 = "CAM2"; CAM3 = "CAM3"; CAM4 = "CAM4"


class Movement(str, Enum):
    STATIC = "STATIC"; PAN = "PAN"; TILT = "TILT"; PUSH_IN = "PUSH_IN"
    PULL_OUT = "PULL_OUT"; TRUCK = "TRUCK"; FOLLOW = "FOLLOW"


MOTIVES = {"情绪推进", "信息揭示", "空间交代"}
TRANSITION_MOTIVES = {"时间流逝", "空间切换", "情绪转折"}


class Dialogue(BaseModel):
    speaker: str
    line: str = Field(max_length=22)


class ShotSpec(BaseModel):
    shotNo: int = Field(ge=1)
    shotSize: ShotSize
    camera: Camera
    movement: Movement
    motive: str
    durationSec: float = Field(ge=4, le=15)
    sceneAnchor: str
    chars: list[str] = Field(min_length=1)
    action: str
    startState: str
    endState: str
    propHolder: dict[str, str]
    dialogue: Dialogue | None = None
    light: str
    genUnit: int = Field(ge=1)
    transition: str | None = None      # 进入本镜的转场动机（首镜为空）

    @field_validator("motive")
    @classmethod
    def motive_closed(cls, v: str) -> str:
        if v not in MOTIVES:
            raise ValueError(f"运镜动机越界: {v}")
        return v

    @field_validator("light")
    @classmethod
    def light_named(cls, v: str) -> str:
        if not v.startswith("主光:"):
            raise ValueError(f"光源未命名: {v}")
        return v

    @field_validator("action")
    @classmethod
    def one_action(cls, v: str) -> str:
        if "、" in v or "+" in v:
            raise ValueError(f"一镜多动作: {v}")
        return v


class Storyboard(BaseModel):
    episodeNo: int = Field(ge=1)
    targetSec: float
    totalSec: float
    shotCount: int = Field(ge=1)
    mode: str = "FULL"                  # FULL / SIMPLIFIED（目标时长不足以容纳 12 镜时的演示口径）
    shots: list[ShotSpec]
    note: str = ""