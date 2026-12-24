"""TSL (Thing Specification Language) parser for Quectel IoT devices."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TslProperty:
    id: int
    code: str
    name: str
    data_type: str              # INT, FLOAT, BOOL, ENUM, TEXT, STRUCT
    mode: str                   # r, rw, w
    unit: str | None = None
    min_val: float | None = None
    max_val: float | None = None
    step: float | None = None
    enum_specs: list[dict] | None = None        # [{"value": "0", "name": "50Hz"}, ...]
    struct_specs: list[TslProperty] = field(default_factory=list)  # sub-props for STRUCT

    @property
    def is_readable(self) -> bool:
        return self.mode in ("r", "rw")

    @property
    def is_writable(self) -> bool:
        return self.mode in ("rw", "w")

    @property
    def has_control(self) -> bool:
        """Whether it gets a switch, select or number, and so needs no sensor."""
        return self.is_writable and (
            self.data_type == "BOOL"
            or (self.data_type == "ENUM" and bool(self.enum_specs))
            or (self.data_type in ("INT", "FLOAT") and self.min_val is not None and self.max_val is not None)
        )


def _parse_one(raw: dict, parent_mode: str = "r") -> TslProperty | None:
    code = (raw.get("code") or "").strip()
    if not code:
        return None

    dtype = (raw.get("dataType") or "TEXT").upper()
    specs = raw.get("specs") or {}

    mode = (raw.get("mode") or raw.get("subType") or parent_mode).lower().strip()
    if mode not in ("r", "rw", "w"):
        mode = "r"

    unit = min_val = max_val = step = None
    enum_specs: list[dict] | None = None
    struct_specs: list[TslProperty] = []

    if isinstance(specs, dict):
        unit = specs.get("unit") or None
        try:
            if "min" in specs:
                min_val = float(specs["min"])
            if "max" in specs:
                max_val = float(specs["max"])
            if "step" in specs:
                step = float(specs["step"])
        except (ValueError, TypeError):
            pass
    elif isinstance(specs, list):
        if dtype == "ENUM":
            enum_specs = [
                {"value": str(s.get("value", "")), "name": str(s.get("name") or s.get("value", ""))}
                for s in specs if isinstance(s, dict)
            ]
        elif dtype == "STRUCT":
            struct_specs = [
                sub for sub in (_parse_one(s, mode) for s in specs if isinstance(s, dict))
                if sub is not None
            ]

    return TslProperty(
        id=int(raw.get("id") or 0),
        code=code,
        name=(raw.get("name") or code).strip(),
        data_type=dtype,
        mode=mode,
        unit=unit,
        min_val=min_val,
        max_val=max_val,
        step=step,
        enum_specs=enum_specs,
        struct_specs=struct_specs,
    )


def parse_tsl(data: dict) -> list[TslProperty]:
    """Parse a TSL API response *data* dict into TslProperty objects."""
    if not isinstance(data, dict):
        return []
    raw_list = (
        data.get("properties")
        or (data.get("tslResourcesInfo") or {}).get("properties")
        or []
    )
    if not isinstance(raw_list, list):
        return []
    return [p for p in (_parse_one(item) for item in raw_list if isinstance(item, dict)) if p is not None]
