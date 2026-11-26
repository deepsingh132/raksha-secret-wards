"""Small data model shared by the two-pass pipeline."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field


@dataclass
class Evidence:
    file: str
    loc: str
    fmt: str
    names: list[tuple[str, str]] = field(default_factory=list)   # (surface, role)
    relatives: list[str] = field(default_factory=list)
    phones: set[str] = field(default_factory=set)
    aadhaars: set[str] = field(default_factory=set)
    abhas: set[str] = field(default_factory=set)
    mrns: set[str] = field(default_factory=set)
    pans: set[str] = field(default_factory=set)
    insurance: set[str] = field(default_factory=set)
    emails: set[str] = field(default_factory=set)
    ages: list[int] = field(default_factory=list)
    dobs: list[dt.date] = field(default_factory=list)
    genders: set[str] = field(default_factory=set)
    villages: set[str] = field(default_factory=set)
    districts: set[str] = field(default_factory=set)
    tehsils: set[str] = field(default_factory=set)
    pins: set[str] = field(default_factory=set)
    dates: list[dt.date] = field(default_factory=list)
    conditions: set[str] = field(default_factory=set)
    is_patient: bool = False

    def merge(self, other: "Evidence") -> None:
        self.names.extend(other.names)
        self.relatives.extend(other.relatives)
        for attr in ("phones", "aadhaars", "abhas", "mrns", "pans", "insurance",
                     "emails", "genders", "villages", "districts", "tehsils",
                     "pins", "conditions"):
            getattr(self, attr).update(getattr(other, attr))
        self.ages.extend(other.ages)
        self.dobs.extend(other.dobs)
        self.dates.extend(other.dates)
        self.is_patient = self.is_patient or other.is_patient


@dataclass
class RecordPlan:
    loc: str
    evidence: Evidence
    patient_key: str | None = None
    pseudonym: str | None = None
    risk_high: bool = False
    date_offset: int = 0
    linked: bool = False


@dataclass
class FileInfo:
    rel: str
    path: str
    sha256: str
    fmt: str  # csv | tsv | json | fhir | text | xml
    encoding: str = "utf-8"
    delimiter: str = ","
    header: list[str] = field(default_factory=list)
    header_kinds: list[str] = field(default_factory=list)
    records: dict[str, RecordPlan] = field(default_factory=dict)
    status: str = "pending"
    reason: str | None = None
    output_rel: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class FilePlan:
    info: FileInfo
    records: dict[str, RecordPlan] = field(default_factory=dict)
