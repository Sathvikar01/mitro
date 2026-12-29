"""Vectors that know where they come from. Two vectors of different spaces are never compared."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import astuple, dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal, Protocol

from mitro.providers.base import Attempt, Calls, Cost, ProviderError, Usage, malformed, tokens

# Two stored texts, such as two memories, are both "document": each is embedded once, when it is
# saved, and is compared with questions and with other texts. So there is no third role.
Role = Literal["document", "query"]
Purpose = Literal["same_claim", "min_similarity", "link"]

NORM_TOLERANCE = 1e-3  # Six decimals or 32-bit numbers change the length by much less than this.
MIN_SAME_PAIRS = 20  # A choice, not a measurement. With fewer, `found` says almost nothing.
CONFIDENCE = 0.95


class SpaceMismatch(ValueError):
    """The two sides are not of one space, so a number would have no meaning."""


class InvalidVector(ValueError):
    """The numbers are not a usable vector. The message never has the numbers."""


class CalibrationRefused(ValueError):
    """The pairs do not support a threshold. Then there is no threshold for this purpose."""


@dataclass(frozen=True, slots=True)
class Recipe:
    """What the provider gets around the text. Another recipe gives other vectors."""

    query_prefix: str = ""
    document_prefix: str = ""  # "{title}" stands for the title of the text.
    query_type: str | None = None  # The provider then adds its own words.
    document_type: str | None = None

    def input_type(self, role: Role) -> str | None:
        return self.query_type if role == "query" else self.document_type

    def render(self, text: str, role: Role, title: str | None = None) -> str:
        prefix = self.query_prefix if role == "query" else self.document_prefix
        return prefix.replace("{title}", "none" if title is None else title) + text

    def takes_title(self, role: Role) -> bool:
        return role == "document" and "{title}" in self.document_prefix


@dataclass(frozen=True, slots=True)
class Space:
    """All that decides the numbers of a vector. A threshold is not here: it is measured later."""

    provider: str
    model: str
    version: str  # Our label. Change it when the provider changes the model behind the same name.
    dimensions: int
    normalised: bool
    recipe: Recipe

    def __post_init__(self) -> None:
        if not (self.provider and self.model and self.version) or self.dimensions < 1:
            raise ValueError("a space needs a provider, a model, a version and a size")

    @property
    def id(self) -> str:
        """The first part is for people. The hash covers every part, so no two spaces share it."""
        parts = json.dumps(astuple(self), separators=(",", ":"))
        digest = hashlib.sha256(parts.encode()).hexdigest()[:16]
        return f"{self.provider}/{self.model}/{self.version}/{self.dimensions}/{digest}"


@dataclass(frozen=True, slots=True)
class Vector:
    space: Space
    # Not in the repr: the numbers come from private text.
    values: tuple[float, ...] = field(repr=False)

    def __post_init__(self) -> None:
        if len(self.values) != self.space.dimensions:
            raise InvalidVector("wrong number of dimensions")
        if any(isinstance(x, bool) or not isinstance(x, int | float) for x in self.values):
            raise InvalidVector("not a number")
        try:
            values = tuple(map(float, self.values))
        except OverflowError:
            raise InvalidVector("not finite") from None
        length = math.hypot(*values)
        if not math.isfinite(length):  # Also when one of the numbers is NaN or infinite.
            raise InvalidVector("not finite")
        if length == 0:
            raise InvalidVector("zero vector")
        # Checked, never repaired: another length means that the space is not what we think it is.
        if self.space.normalised and abs(length - 1) > NORM_TOLERANCE:
            raise InvalidVector("not normalised")
        object.__setattr__(self, "values", values)


def similarity(a: Vector, b: Vector) -> float:
    """The cosine, from -1 to 1. It has a meaning only next to a calibration of the same space."""
    if a.space != b.space:
        raise SpaceMismatch(f"{a.space.id} is not {b.space.id}")
    one, two = math.hypot(*a.values), math.hypot(*b.values)
    cosine = math.fsum((x / one) * (y / two) for x, y in zip(a.values, b.values, strict=True))
    return max(-1.0, min(1.0, cosine))


class Embedder(Protocol):
    @property
    def space(self) -> Space: ...

    @property
    def max_texts(self) -> int:
        """The most texts of one call. The caller makes the batches, so it can keep each one."""
        ...

    async def embed(
        self,
        texts: Sequence[str],
        role: Role,
        calls: Calls,
        *,
        titles: Sequence[str | None] | None = None,
    ) -> list[Vector]:
        """One vector for each text, in the same order, or a `ProviderError` and no vector.

        No texts: an empty list and no request. An empty text is a mistake of the caller. `titles`
        are only for a space that has a place for them, or the call is "unsupported".
        """
        ...


# For the adapters ---------------------------------------------------------------------------


def prepare(
    space: Space,
    texts: Sequence[str],
    role: Role,
    titles: Sequence[str | None] | None,
    max_texts: int,
) -> list[str]:
    """The final texts. What the provider cannot do is refused before a request is paid."""
    if role not in ("document", "query"):
        raise ValueError("the role is document or query")
    if isinstance(texts, str) or any(not text.strip() for text in texts):
        raise ValueError("a list of texts that are not empty is needed")
    if titles is not None and len(titles) != len(texts):
        raise ValueError("one title for each text is needed")
    if len(texts) > max_texts or (titles is not None and not space.recipe.takes_title(role)):
        raise ProviderError(space.provider, "embedding", "unsupported")
    return [
        space.recipe.render(text, role, title)
        for text, title in zip(texts, titles or [None] * len(texts), strict=True)
    ]


def finish(
    space: Space, data: Mapping[str, Any], attempt: Attempt, count: int, price: Cost | None
) -> list[Vector]:
    """Usage first, then the vectors: a reply that is not usable is still billed."""
    usage = data.get("usage")
    total = tokens(usage.get("total_tokens")) if isinstance(usage, dict) else None
    if total is not None:
        attempt.usage = Usage(input_tokens=total)
        if price is not None:
            attempt.cost = Cost(price.amount * total / Decimal(1_000_000), price.currency)
    try:
        return read_vectors(space, data.get("data"), count)
    except InvalidVector:
        pass  # Raised below, so that the error does not carry the reply with it.
    raise malformed(space.provider, attempt)


def read_vectors(space: Space, items: Any, count: int) -> list[Vector]:
    """The vectors by their index. Each index from 0 to `count` - 1 must be there exactly once."""
    if not isinstance(items, list) or len(items) != count:
        raise InvalidVector("wrong number of vectors")
    found: dict[int, Vector] = {}
    for item in items:
        index = item.get("index") if isinstance(item, dict) else None
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < count:
            raise InvalidVector("wrong index")
        if index in found:
            raise InvalidVector("the same index twice")
        values = item.get("embedding")
        if not isinstance(values, list):
            raise InvalidVector("no numbers")
        found[index] = Vector(space, tuple(values))
    return [found[i] for i in range(count)]


# Thresholds ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Pair:
    """Two texts that a person judged, and their score in one space. It holds no text."""

    space_id: str
    score: float
    same: bool


@dataclass(frozen=True, slots=True)
class Calibration:
    """A threshold as data about a space. A score that is equal or higher is a match."""

    space_id: str
    purpose: Purpose
    value: float
    day: date
    # "calibrated": by `calibrate`. "measured": on data, without a bound. "chosen": without data.
    origin: Literal["calibrated", "measured", "chosen"]
    data_id: str | None = None
    same_pairs: int | None = None  # None: not recorded.
    different_pairs: int | None = None
    found: int | None = None  # Same pairs at or above the value.
    false_matches: int | None = None  # Different pairs at or above the value.
    max_false_rate: float | None = None
    upper_bound: float | None = None  # Of the real false-match rate, with `CONFIDENCE`.
    note: str = ""


def calibrate(
    space: Space,
    purpose: Purpose,
    pairs: Iterable[Pair],
    *,
    max_false_rate: float,
    data_id: str,
    day: date,
) -> Calibration:
    """The lowest threshold whose false-match rate stays under the limit with `CONFIDENCE`.

    How many false matches are allowed follows from the number of different pairs only, never from
    their scores. That keeps the bound valid although the same pairs also choose the value. It
    holds for independent pairs that are like the real ones.
    """
    pairs = list(pairs)
    if not 0 < max_false_rate < 1 or not data_id:
        raise ValueError("a rate between 0 and 1 and the id of the data are needed")
    if any(pair.space_id != space.id for pair in pairs):
        raise SpaceMismatch("a pair was scored in another space")
    if any(isinstance(p.score, bool) or not -1 <= p.score <= 1 for p in pairs):
        raise ValueError("a score is not a cosine")
    same = [p.score for p in pairs if p.same]
    different = sorted((p.score for p in pairs if not p.same), reverse=True)
    allowed = _allowed(len(different), max_false_rate)
    if allowed is None or len(same) < MIN_SAME_PAIRS:
        raise CalibrationRefused(
            f"too few pairs: {len(same)} same, {len(different)} different;"
            f" needed: {MIN_SAME_PAIRS} and {_needed(max_false_rate)}"
        )
    value = math.nextafter(different[allowed], math.inf)
    found = sum(score >= value for score in same)
    if not found:
        raise CalibrationRefused("no same pair is above the threshold")
    return Calibration(
        space_id=space.id,
        purpose=purpose,
        value=value,
        day=day,
        origin="calibrated",
        data_id=data_id,
        same_pairs=len(same),
        different_pairs=len(different),
        found=found,
        false_matches=sum(score >= value for score in different),
        max_false_rate=max_false_rate,
        upper_bound=_upper_bound(allowed, len(different)),
    )


def calibration_for(
    records: Iterable[Calibration], space: Space, purpose: Purpose
) -> Calibration | None:
    """The newest record for exactly this space and purpose. No other number takes its place."""
    fitting = [r for r in records if r.space_id == space.id and r.purpose == purpose]
    return max(fitting, key=lambda r: (r.day, r.value), default=None)


def is_match(a: Vector, b: Vector, purpose: Purpose, records: Iterable[Calibration]) -> bool:
    """Without a calibration nothing matches by meaning. The caller still has the words."""
    score = similarity(a, b)
    record = calibration_for(records, a.space, purpose)
    return record is not None and score >= record.value


def _at_most(k: int, n: int, rate: float) -> float:
    """The chance of at most `k` false matches in `n` pairs. In logarithms, for a large `n`."""
    logs = (
        math.lgamma(n + 1)
        - math.lgamma(i + 1)
        - math.lgamma(n - i + 1)
        + i * math.log(rate)
        + (n - i) * math.log1p(-rate)
        for i in range(k + 1)
    )
    return math.fsum(map(math.exp, logs))


def _needed(rate: float) -> int:
    """The number of different pairs from which zero false matches prove the rate."""
    return math.ceil(math.log(1 - CONFIDENCE) / math.log1p(-rate))


def _allowed(n: int, rate: float) -> int | None:
    """The most false matches in `n` pairs that still prove the rate. None: `n` is too small."""
    if n < _needed(rate):
        return None
    low, high = 0, n  # `low` is always good and `high` never is.
    while high - low > 1:
        middle = (low + high) // 2
        if _at_most(middle, n, rate) <= 1 - CONFIDENCE:
            low = middle
        else:
            high = middle
    return low


def _upper_bound(k: int, n: int) -> float:
    """The exact one-sided limit (Clopper and Pearson), found by halving. Needs `k` < `n`."""
    low, high = 0.0, 1.0
    for _ in range(50):
        middle = (low + high) / 2
        if _at_most(k, n, middle) > 1 - CONFIDENCE:
            low = middle
        else:
            high = middle
    return high
