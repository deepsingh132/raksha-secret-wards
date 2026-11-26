"""Conservative identity resolution across hospitals, formats and scripts.

We use union-find, but only union when the combined cluster is internally
consistent.  Precision matters more than recall: a false merge corrupts two
patients' histories, while a missed link costs nothing.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .detect import normalise_mrn
from .model import Evidence, RecordPlan
from .names import normalize_name, phonetic_key
from .patterns import NON_NAME_TOKENS, ascii_digits
from .privacy import age_band, date_shift_days, pseudonym


def _digits(value: str) -> str:
    return "".join(ch for ch in ascii_digits(value) if ch.isdigit())


def _name_keys(ev: Evidence) -> set[str]:
    keys: set[str] = set()
    for surface, role in ev.names:
        norm = normalize_name(surface)
        tokens = [t for t in norm.split() if t not in NON_NAME_TOKENS]
        if len(tokens) == 0:
            continue
        norm = " ".join(tokens)
        if len(norm) >= 3:
            keys.add("n:" + norm)
            p = phonetic_key(surface)
            if p:
                keys.add("p:" + p)
            if len(tokens) >= 2:
                keys.add("n:" + tokens[0] + " " + tokens[-1])
                keys.add("p:" + phonetic_key(tokens[0] + " " + tokens[-1]))
    return keys


def _relative_keys(ev: Evidence) -> set[str]:
    keys: set[str] = set()
    for surface in ev.relatives:
        norm = normalize_name(surface)
        tokens = [t for t in norm.split() if t not in NON_NAME_TOKENS]
        norm = " ".join(tokens)
        if len(norm) >= 3:
            keys.add("n:" + norm)
            p = phonetic_key(surface)
            if p:
                keys.add("p:" + p)
    return keys


@dataclass
class Cluster:
    indices: list[int] = field(default_factory=list)
    aadhaars: set[str] = field(default_factory=set)
    abhas: set[str] = field(default_factory=set)
    pans: set[str] = field(default_factory=set)
    phones: set[str] = field(default_factory=set)
    emails: set[str] = field(default_factory=set)
    mrns: set[str] = field(default_factory=set)
    genders: set[str] = field(default_factory=set)
    ages: list[int] = field(default_factory=list)
    districts: set[str] = field(default_factory=set)
    villages: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)
    conditions: set[str] = field(default_factory=set)

    def absorb(self, ev: Evidence) -> None:
        self.aadhaars.update(ev.aadhaars)
        self.abhas.update(ev.abhas)
        self.pans.update(ev.pans)
        self.phones.update(ev.phones)
        self.emails.update(ev.emails)
        self.mrns.update(ev.mrns)
        self.genders.update(ev.genders)
        self.ages.extend(ev.ages)
        self.districts.update(ev.districts)
        self.villages.update(ev.villages)
        self.conditions.update(ev.conditions)
        for surface, _ in ev.names:
            norm = normalize_name(surface)
            if norm:
                self.names.add(norm)

    def compatible_with(self, ev: Evidence) -> bool:
        if self.aadhaars and ev.aadhaars and not (self.aadhaars & ev.aadhaars):
            return False
        if self.abhas and ev.abhas and not (self.abhas & ev.abhas):
            return False
        if self.pans and ev.pans and not (self.pans & ev.pans):
            return False
        if self.genders and ev.genders and not (self.genders & ev.genders):
            return False
        if self.ages and ev.ages:
            lo, hi = min(self.ages), max(self.ages)
            for age in ev.ages:
                if age < lo - 5 or age > hi + 5:
                    return False
        return True


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return True
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        return True


def _shared_count(a: set[str], b: set[str]) -> bool:
    return bool(a and b and (a & b))


def _pair_score(a: Evidence, b: Evidence) -> float:
    score = 0.0
    if _shared_count(a.aadhaars, b.aadhaars) or _shared_count(a.abhas, b.abhas):
        score += 12
    if _shared_count(a.pans, b.pans):
        score += 10
    if _shared_count(a.phones, b.phones):
        score += 8
    if _shared_count(a.emails, b.emails):
        score += 8
    if _shared_count(a.mrns, b.mrns):
        score += 10
    if _shared_count(a.insurance, b.insurance):
        score += 6

    na, nb = {normalize_name(n) for n, _ in a.names if normalize_name(n)}, {
        normalize_name(n) for n, _ in b.names if normalize_name(n)
    }
    if na and nb:
        if na & nb:
            score += 3
        elif any(phonetic_key(x) and phonetic_key(x) == phonetic_key(y) for x in na for y in nb):
            score += 2
    ra = {normalize_name(x) for x in a.relatives if normalize_name(x)}
    rb = {normalize_name(x) for x in b.relatives if normalize_name(x)}
    if ra and rb:
        if ra & rb:
            score += 3
        elif any(phonetic_key(x) and phonetic_key(x) == phonetic_key(y) for x in ra for y in rb):
            score += 2
    if a.dobs and b.dobs and set(a.dobs) & set(b.dobs):
        score += 5
    if a.ages and b.ages and min(abs(x - y) for x in a.ages for y in b.ages) <= 1:
        score += 2
    if a.villages and b.villages and a.villages & b.villages:
        score += 2
    if a.districts and b.districts and a.districts & b.districts:
        score += 1
    if a.genders and b.genders and a.genders & b.genders:
        score += 1
    return score


def _strong_evidence(a: Evidence, b: Evidence) -> bool:
    for attr in ("aadhaars", "abhas", "pans", "phones", "emails", "mrns", "insurance"):
        if _shared_count(getattr(a, attr), getattr(b, attr)):
            return True
    ra = {normalize_name(x) for x in a.relatives if normalize_name(x)}
    rb = {normalize_name(x) for x in b.relatives if normalize_name(x)}
    if ra and rb and (ra & rb):
        return True
    if a.dobs and b.dobs and set(a.dobs) & set(b.dobs):
        return True
    return False


def _strong_conflict(a: Evidence, b: Evidence) -> bool:
    # Masked Aadhaar (last four digits) is a clue, not a national identifier.
    aa = {x for x in a.aadhaars if len(x) >= 8}
    bb = {x for x in b.aadhaars if len(x) >= 8}
    if aa and bb and not (aa & bb):
        return True
    abha_a = {x for x in a.abhas if len(x) >= 10}
    abha_b = {x for x in b.abhas if len(x) >= 10}
    if abha_a and abha_b and not (abha_a & abha_b):
        return True
    if a.pans and b.pans and not (a.pans & b.pans):
        return True
    if a.genders and b.genders and not (a.genders & b.genders):
        return True
    if a.ages and b.ages and min(abs(x - y) for x in a.ages for y in b.ages) > 6:
        return True
    return False


def _canonical_key(cluster: Cluster, records: list[RecordPlan], indices: list[int]) -> str:
    for values in (
        {x for x in cluster.aadhaars if len(x) >= 12},
        {x for x in cluster.abhas if len(x) >= 10},
        {x for x in cluster.pans if len(x) == 10},
        cluster.emails,
        cluster.phones,
        cluster.mrns,
    ):
        if values:
            return sorted(values)[0]
    # No strong identifier: build a stable descriptor from the most complete record.
    best = None
    best_score = -1
    for idx in indices:
        ev = records[idx].evidence
        score = len(ev.names) + len(ev.dobs) + len(ev.villages) + len(ev.ages)
        if score > best_score:
            best_score = score
            best = ev
    if best is None:
        return f"rec:{records[indices[0]].evidence.file}:{records[indices[0]].loc}"
    name = sorted(normalize_name(n) for n, _ in best.names if normalize_name(n))
    rel = sorted(normalize_name(r) for r in best.relatives if normalize_name(r))
    bits = [name[0] if name else "", rel[0] if rel else ""]
    if best.dobs:
        bits.append(min(best.dobs).isoformat())
    elif best.ages:
        bits.append(str(min(best.ages)))
    if best.districts:
        bits.append(sorted(best.districts)[0])
    if best.villages:
        bits.append(sorted(best.villages)[0])
    key = "|".join(b for b in bits if b)
    return key or f"rec:{best.file}:{best.loc}"


def _is_multi_patient(ev: Evidence) -> bool:
    """A directory/index file can contain many patients; it must not bridge them."""
    distinct_names = {normalize_name(n) for n, _ in ev.names if normalize_name(n)}
    if len(ev.mrns) >= 3 and len(distinct_names) >= 3:
        return True
    if len(ev.aadhaars) > 1 or len(ev.abhas) > 1 or len(ev.pans) > 1:
        return True
    return False


def link_records(records: list[RecordPlan], secret: bytes,
                 shift_max_days: int = 180) -> list[Cluster]:
    """Assign a stable pseudonym and date offset to each record in place."""
    n = len(records)
    uf = UnionFind(n)
    multi = {i for i, record in enumerate(records) if _is_multi_patient(record.evidence)}
    # Strong identifiers first.  We deliberately do NOT union on phone,
    # insurance or masked Aadhaar: families share phones and policies, and a
    # four-digit mask is not unique.  Those remain useful weak clues below.
    strong_specs = (
        ("aadhaars", lambda v: len(v) >= 12),
        ("abhas", lambda v: len(v) >= 10),
        ("pans", lambda v: len(v) == 10),
        ("emails", lambda v: "@" in v),
        ("mrns", lambda v: len(v) >= 5),
    )
    for attr, keep in strong_specs:
        buckets: dict[str, list[int]] = defaultdict(list)
        for i, record in enumerate(records):
            for value in getattr(record.evidence, attr):
                if keep(value):
                    buckets[value].append(i)
        for value, indices in sorted(buckets.items()):
            indices = sorted(set(indices))
            for other in indices[1:]:
                a, b = indices[0], other
                if a in multi or b in multi:
                    continue
                if not _strong_conflict(records[a].evidence, records[b].evidence):
                    uf.union(a, b)

    # Weak matches: same name key, then a second clue.
    name_buckets: dict[str, list[int]] = defaultdict(list)
    for i, record in enumerate(records):
        for key in _name_keys(record.evidence):
            name_buckets[key].append(i)
    candidates: list[tuple[float, int, int]] = []
    seen_pairs: set[tuple[int, int]] = set()
    for key, indices in name_buckets.items():
        indices = sorted(set(indices))
        if len(indices) > 80:  # avoid quadratic blow-up on very common names
            continue
        for x in range(len(indices)):
            for y in range(x + 1, len(indices)):
                a, b = indices[x], indices[y]
                if a == b or (a, b) in seen_pairs:
                    continue
                seen_pairs.add((a, b))
                if a in multi or b in multi:
                    continue
                if _strong_conflict(records[a].evidence, records[b].evidence):
                    continue
                score = _pair_score(records[a].evidence, records[b].evidence)
                shared = _name_keys(records[a].evidence) & _name_keys(records[b].evidence)
                full_exact = any(k.startswith("n:") and " " in k[2:] for k in shared)
                full_phonetic = any(k.startswith("p:") and " " in k[2:] for k in shared)
                single = any(" " not in k[2:] for k in shared)
                strong = _strong_evidence(records[a].evidence, records[b].evidence)
                if full_exact:
                    threshold = 5
                elif full_phonetic:
                    threshold = 6 if strong else 8
                elif single:
                    # A first name alone is not an identity.  Require a phone,
                    # MRN, relative, DOB or other independent clue.
                    if not strong:
                        continue
                    threshold = 8
                else:
                    continue
                if score >= threshold:
                    candidates.append((score, a, b))
    candidates.sort(key=lambda t: (-t[0], t[1], t[2]))
    for _, a, b in candidates:
        if a in multi or b in multi:
            continue
        ra, rb = uf.find(a), uf.find(b)
        if ra == rb:
            continue
        # Build a temporary cluster to check consistency.
        members = [i for i in range(n) if uf.find(i) in (ra, rb)]
        temp = Cluster()
        for i in members:
            temp.absorb(records[i].evidence)
        # Check national identifiers and gender once more.
        if len(temp.aadhaars) > 1 or len(temp.abhas) > 1 or len(temp.pans) > 1:
            continue
        if len(temp.genders) > 1:
            continue
        if temp.ages and max(temp.ages) - min(temp.ages) > 12:
            continue
        uf.union(a, b)

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(i)

    clusters: list[Cluster] = []
    for root in sorted(groups):
        indices = sorted(groups[root])
        cluster = Cluster()
        for i in indices:
            cluster.absorb(records[i].evidence)
        key = _canonical_key(cluster, records, indices)
        pid = pseudonym(secret, key)
        offset = date_shift_days(secret, key, shift_max_days)
        for i in indices:
            if i in multi:
                # Keep the document sanitised, but do not claim a patient.
                local = f"rec:{records[i].evidence.file}:{records[i].loc}"
                records[i].patient_key = None
                records[i].pseudonym = None
                records[i].date_offset = date_shift_days(secret, local, shift_max_days)
                records[i].linked = False
                continue
            records[i].patient_key = key
            records[i].pseudonym = pid
            records[i].date_offset = offset
            records[i].linked = True
        clusters.append(cluster)
    return clusters


def mark_risk(clusters: list[Cluster], records: list[RecordPlan],
              min_group: int = 5, rare_max: int = 2) -> None:
    """Flag clusters whose quasi-identifier combination is too rare."""
    age_gender_district: Counter[tuple[str, str, str]] = Counter()
    condition_counts: Counter[str] = Counter()
    cluster_meta: list[tuple[str, str, str, set[str]]] = []
    for cluster in clusters:
        age = int(sum(cluster.ages) / len(cluster.ages)) if cluster.ages else -1
        gender = sorted(cluster.genders)[0] if cluster.genders else ""
        district = sorted(cluster.districts)[0] if cluster.districts else ""
        band = age_band(age, 5) if age >= 0 else "[AGE]"
        age_gender_district[(band, gender, district)] += 1
        for condition in cluster.conditions:
            condition_counts[condition] += 1
        cluster_meta.append((band, gender, district, set(cluster.conditions)))

    high: set[tuple[str, str, str, frozenset[str]]] = set()
    for band, gender, district, conditions in cluster_meta:
        rare = any(condition_counts[c] <= rare_max for c in conditions)
        unique = age_gender_district[(band, gender, district)] < min_group
        if rare or unique:
            high.add((band, gender, district, frozenset(conditions)))

    for record in records:
        ev = record.evidence
        age = int(sum(ev.ages) / len(ev.ages)) if ev.ages else -1
        band = age_band(age, 5) if age >= 0 else "[AGE]"
        gender = sorted(ev.genders)[0] if ev.genders else ""
        district = sorted(ev.districts)[0] if ev.districts else ""
        key = (band, gender, district, frozenset(ev.conditions))
        # Match either the exact key or any high-risk key sharing the rare condition.
        if key in high:
            record.risk_high = True
        elif any(
            h[3] & key[3] and (h[0] == key[0] or h[2] == key[2])
            for h in high
        ):
            record.risk_high = True
