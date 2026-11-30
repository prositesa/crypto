"""PAPER-only exact arithmetic over original finite computed400 components.

A flat immutable expression graph keeps sums and NAV ratios losslessly. Values
are original bounded Decimal pieces, not a claim of analytical Core accuracy.
No scalar wider than the approved policy is constructed, stored or returned.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from trader_domain.paper_money import (
    PAPER_MONEY_MAX_DIGITS,
    PAPER_MONEY_MAX_TEXT,
    paper_decimal_text,
)
from trader_domain.risk_intent import RiskBook


def _text(value: str) -> str:
    if not value or "\x00" in value:
        raise ValueError("native text is nonempty and contains no NUL")
    return value


Text = Annotated[StrictStr, AfterValidator(_text)]

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Dimensions = tuple[tuple[Text, StrictInt], ...]


def _money(value: Decimal) -> Decimal:
    paper_decimal_text(value)
    return value


Money = Annotated[Decimal, Field(strict=True, allow_inf_nan=False), AfterValidator(_money)]


class PaperCashError(ValueError):
    """An invalid exact PAPER graph or a refused scalar projection."""


class PaperCashScalarUnavailableError(PaperCashError):
    """Use the explicit exact reader; no rounded or omitted scalar is supplied."""


class _Frozen(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, revalidate_instances="always"
    )


class PaperCashPart(_Frozen):
    component_id: Text
    native_amount: Money
    sign: Literal[-1, 1]
    unit: Text
    dimensions: Dimensions
    source_id: Text
    source_utc_ns: StrictInt = Field(ge=0)
    prefix_sha256: Digest

    @field_validator("sign", mode="before")
    @classmethod
    def native_sign(cls, value: object) -> object:
        if type(value) is not int:
            raise PaperCashError("PAPER_CASH_NATIVE_SIGN_REQUIRED")
        return value


class _Value(_Frozen):
    kind: Literal["VALUE"]
    part: PaperCashPart


class _Identity(_Frozen):
    kind: Literal["ZERO", "ONE"]
    dimensions: Dimensions


class _Operation(_Frozen):
    kind: Literal["ADD", "SUB", "MUL", "DIV"]
    left: StrictInt = Field(ge=0)
    right: StrictInt = Field(ge=0)


Node = Annotated[_Value | _Identity | _Operation, Field(discriminator="kind")]


def _dimension(value: Dimensions) -> Dimensions:
    if (
        tuple(sorted(value)) != value
        or len(dict(value)) != len(value)
        or any(not e for _, e in value)
    ):
        raise PaperCashError("PAPER_CASH_DIMENSIONS_NOT_CANONICAL")
    return value


def asset_dimensions(asset: str) -> Dimensions:
    return (("asset:" + asset, 1),)


def nav_dimensions(venue: str) -> Dimensions:
    return (("nav:" + venue, 1),)


USD: Dimensions = (("USD", 1),)
DIMENSIONLESS: Dimensions = ()


def _combine_dimensions(left: Dimensions, right: Dimensions, sign: int) -> Dimensions:
    result = dict(left)
    for key, power in right:
        result[key] = result.get(key, 0) + sign * power
    return tuple(sorted((k, v) for k, v in result.items() if v))


def _operation_value(
    node: _Operation, left: Fraction, right: Fraction, ld: Dimensions, rd: Dimensions
) -> tuple[Fraction, Dimensions]:
    if node.kind in {"ADD", "SUB"}:
        if ld != rd:
            raise PaperCashError("PAPER_CASH_ADDS_DIFFERENT_UNITS")
        return (left + right if node.kind == "ADD" else left - right), ld
    if node.kind == "MUL":
        return left * right, _combine_dimensions(ld, rd, 1)
    if not right:
        raise PaperCashError("PAPER_CASH_ZERO_DENOMINATOR")
    return left / right, _combine_dimensions(ld, rd, -1)


def _reachable(nodes: tuple[Node, ...]) -> None:
    pending, seen = [len(nodes) - 1], set()
    while pending:
        index = pending.pop()
        if index in seen:
            continue
        seen.add(index)
        node = nodes[index]
        if isinstance(node, _Operation):
            pending.extend((node.left, node.right))
    if seen != set(range(len(nodes))):
        raise PaperCashError("PAPER_CASH_UNUSED_ORIGINAL_COMPONENT")


def _structure(nodes: tuple[Node, ...]) -> Dimensions:
    dimensions = []
    for index, node in enumerate(nodes):
        if type(node) is _Value:
            dimensions.append(_dimension(node.part.dimensions))
        elif type(node) is _Identity:
            dimensions.append(_dimension(node.dimensions))
        elif type(node) is _Operation and node.left < index and node.right < index:
            left, right = dimensions[node.left], dimensions[node.right]
            if node.kind in {"ADD", "SUB"}:
                if left != right:
                    raise PaperCashError("PAPER_CASH_ADDS_DIFFERENT_UNITS")
                dimensions.append(left)
            else:
                dimensions.append(_combine_dimensions(left, right, 1 if node.kind == "MUL" else -1))
        else:
            raise PaperCashError("PAPER_CASH_FORWARD_OR_CYCLIC_NODE")
    if not dimensions:
        raise PaperCashError("PAPER_CASH_COMPLETE_GRAPH_REQUIRED")
    _reachable(nodes)
    return dimensions[-1]


def _evaluate(nodes: tuple[Node, ...]) -> tuple[Fraction, Dimensions]:
    values: list[Fraction] = []
    dimensions: list[Dimensions] = []
    for index, node in enumerate(nodes):
        if isinstance(node, _Value):
            if type(node) is not _Value:
                raise PaperCashError("PAPER_CASH_EXACT_NODE_REQUIRED")
            values.append(node.part.sign * Fraction(node.part.native_amount))
            dimensions.append(_dimension(node.part.dimensions))
        elif isinstance(node, _Identity):
            if type(node) is not _Identity:
                raise PaperCashError("PAPER_CASH_EXACT_NODE_REQUIRED")
            values.append(Fraction(int(node.kind == "ONE")))
            dimensions.append(_dimension(node.dimensions))
        else:
            if type(node) is not _Operation or node.left >= index or node.right >= index:
                raise PaperCashError("PAPER_CASH_FORWARD_OR_CYCLIC_NODE")
            left, right = values[node.left], values[node.right]
            ld, rd = dimensions[node.left], dimensions[node.right]
            value, unit = _operation_value(node, left, right, ld, rd)
            values.append(value)
            dimensions.append(unit)
    if not values:
        raise PaperCashError("PAPER_CASH_COMPLETE_GRAPH_REQUIRED")
    return values[-1], dimensions[-1]


def scalar400_exact(value: Fraction) -> Decimal:
    denominator, twos, fives = value.denominator, 0, 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise PaperCashScalarUnavailableError("PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED")
    scale = max(twos, fives)
    coefficient = value.numerator * 2 ** (scale - twos) * 5 ** (scale - fives)
    while coefficient and coefficient % 10 == 0:
        coefficient //= 10
        scale -= 1
    if abs(coefficient).bit_length() > 4 * (PAPER_MONEY_MAX_DIGITS + 1):
        raise PaperCashScalarUnavailableError("PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED")
    digits = str(abs(coefficient))
    point = len(digits) - scale
    length = point if scale <= 0 else len(digits) + 1 if point > 0 else 2 + scale
    if len(digits) > PAPER_MONEY_MAX_DIGITS or length + int(coefficient < 0) > PAPER_MONEY_MAX_TEXT:
        raise PaperCashScalarUnavailableError("PAPER_EXACT_CASH_COMPONENT_READER_REQUIRED")
    result = Decimal((int(coefficient < 0), tuple(map(int, digits)), -scale))
    paper_decimal_text(result)
    return result


class PaperCashAmount(_Frozen):
    version: Literal[1]
    book: Literal[RiskBook.PAPER]
    unit: Text
    dimensions: Dimensions
    root_sha256: Digest
    utc_ns: StrictInt = Field(ge=0)
    nodes: tuple[Node, ...] = Field(min_length=1)

    @field_validator("version", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise PaperCashError("PAPER_CASH_NATIVE_VERSION_REQUIRED")
        return value

    @model_validator(mode="after")
    def complete(self) -> Self:
        dimensions = _structure(self.nodes)
        if _dimension(self.dimensions) != dimensions:
            raise PaperCashError("PAPER_CASH_BOOK_OR_RESULT_UNIT_CHANGED")
        originals: dict[tuple[str, str, int], PaperCashPart] = {}
        for part in self.parts:
            if part.source_utc_ns > self.utc_ns:
                raise PaperCashError("PAPER_CASH_FUTURE_COMPONENT")
            key = part.prefix_sha256, part.component_id, part.source_utc_ns
            if key in originals and originals[key].model_dump_json() != part.model_dump_json():
                raise PaperCashError("PAPER_CASH_ORIGINAL_COMPONENT_CHANGED")
            originals[key] = part
        _evaluate(self.nodes)
        return self

    @property
    def parts(self) -> tuple[PaperCashPart, ...]:
        return tuple(node.part for node in self.nodes if isinstance(node, _Value))

    def fraction(self) -> Fraction:
        return _evaluate(self.nodes)[0]

    def scalar400_exact(self) -> Decimal:
        return scalar400_exact(self.fraction())

    def projection(self) -> dict[str, object]:
        return {
            "paper_cash_domain": "PAPER_EXACT_COMPONENTS_V1",
            "value": self.model_dump(mode="json"),
        }

    def at(self, *, root: str, utc: int) -> Self:
        return type(self)(**{**dict(self), "root_sha256": root, "utc_ns": utc})

    @classmethod
    def identity(cls, *, one: bool, unit: str, dimensions: Dimensions, root: str, utc: int) -> Self:
        return cls(
            version=1,
            book=RiskBook.PAPER,
            unit=unit,
            dimensions=dimensions,
            root_sha256=root,
            utc_ns=utc,
            nodes=(_Identity(kind="ONE" if one else "ZERO", dimensions=dimensions),),
        )

    @classmethod
    def original(cls, part: PaperCashPart, *, root: str, utc: int) -> Self:
        return cls(
            version=1,
            book=RiskBook.PAPER,
            unit=part.unit,
            dimensions=part.dimensions,
            root_sha256=root,
            utc_ns=utc,
            nodes=(_Value(kind="VALUE", part=part),),
        )

    def combine(
        self,
        other: "PaperCashAmount",
        kind: Literal["ADD", "SUB", "MUL", "DIV"],
        *,
        unit: str,
        root: str,
        utc: int,
    ) -> "PaperCashAmount":
        if type(self) is not PaperCashAmount or type(other) is not PaperCashAmount:
            raise PaperCashError("PAPER_CASH_EXACT_NATIVE_CARRIER_REQUIRED")
        nodes: list[Node] = []
        known: dict[str, int] = {}
        ends = []
        for source in (self.nodes, other.nodes):
            mapping: dict[int, int] = {}
            for index, original in enumerate(source):
                node = original
                if isinstance(original, _Operation):
                    node = _Operation(
                        kind=original.kind,
                        left=mapping[original.left],
                        right=mapping[original.right],
                    )
                key = node.model_dump_json()
                target = known.get(key)
                if target is None:
                    target = len(nodes)
                    known[key] = target
                    nodes.append(node)
                mapping[index] = target
            ends.append(mapping[len(source) - 1])
        nodes.append(_Operation(kind=kind, left=ends[0], right=ends[1]))
        _, dimensions = _evaluate(tuple(nodes))
        return PaperCashAmount(
            version=1,
            book=RiskBook.PAPER,
            unit=unit,
            dimensions=dimensions,
            root_sha256=root,
            utc_ns=utc,
            nodes=tuple(nodes),
        )


def cash_fraction(value: Decimal | PaperCashAmount) -> Fraction:
    """Named exact carrier only; Decimal retains the original Fraction(value) branch."""
    if type(value) is PaperCashAmount:
        return PaperCashAmount.model_validate(value, strict=True).fraction()
    if not isinstance(value, Decimal) or not value.is_finite():
        raise PaperCashError("PAPER_CASH_NATIVE_CARRIER_OR_DECIMAL_REQUIRED")
    return Fraction(value)


def cash_scalar(value: Decimal | PaperCashAmount) -> Decimal:
    if type(value) is PaperCashAmount:
        return PaperCashAmount.model_validate(value, strict=True).scalar400_exact()
    if not isinstance(value, Decimal) or not value.is_finite():
        raise PaperCashError("PAPER_CASH_NATIVE_CARRIER_OR_DECIMAL_REQUIRED")
    return value
