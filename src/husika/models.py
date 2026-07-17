"""Core data structures for the Husika Alert pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class RiskEvent:
    """A structured hazard signal detected for one district."""
    district_id: str
    district_name: str
    country: str
    hazard: str                 # "drought" | "flood"
    severity: str               # "watch" | "alert" | "emergency"
    season: str
    spi3: float | None          # real, from CHIRPS via ClimateSERV
    spi6: float | None
    spi12: float | None
    seasonal_deficit_pct: float # last ~3 months observed vs climatology (negative = dry)
    recent_deficit_pct: float   # last ~4 dekads vs climatology
    rationale: list[str] = field(default_factory=list)
    communities: list[str] = field(default_factory=list)  # match tags for analog lookup
    region_tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Analog:
    """The most-similar past event, for the 'remember last time' nudge.

    Prefers a disaster the community actually *named*, because a named event
    ('Lopiar', 'Sima', 'Akoro') triggers memory far more than a bare year.
    """
    event_id: str
    year: int
    year_label: str             # display label, e.g. "Lopiar (1979-1981)"
    local_name: str             # the community's name for it, or ""
    name_meaning: str           # what the name means, or ""
    impact_short: str
    similarity: float           # 0..1, higher = more similar
    source: str
    is_named: bool = False

    def memory_phrase(self, language: str = "en") -> str:
        """The vivid reference used in the 'remember last time' nudge line."""
        if self.local_name:
            if self.name_meaning:
                return f"{self.local_name} -- {self.name_meaning}"
            return self.local_name
        return self.year_label

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Alert:
    """One ready-to-send, audience-specific alert."""
    district_id: str
    audience: str               # farmer | pastoralist | health_worker | officer
    language: str               # en | sw | ...
    hazard: str
    severity: str
    messenger: str
    channel: str                # sms | whatsapp | radio
    body: str
    levers: dict                # which nudges were used + their provenance
    grounding: dict             # the source facts this alert is allowed to state
    translation: str            # human-template | english-source | llm
    status: str = "draft"       # draft | approved | edited | rejected

    def to_dict(self) -> dict:
        return asdict(self)
