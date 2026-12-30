"""Period and money primitives shared by all Finora modules."""

import re
from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

Period = Literal["FY_2025_26", "TY_2026_27"]
Source = Literal[
    "Salary",
    "Savings interest",
    "Fixed deposit interest",
    "Dividends",
    "Rental income",
    "Capital gains",
    "Freelancing",
    "Business income",
    "Other income",
]
PERIODS = [
    ("FY_2025_26", "FY 2025–26", date(2025, 4, 1), date(2026, 3, 31)),
    ("TY_2026_27", "Tax Year 2026–27", date(2026, 4, 1), date(2027, 3, 31)),
]
INDIA = ZoneInfo("Asia/Kolkata")


def period_for(day: date) -> str:
    for key, _, start, end in PERIODS:
        if start <= day <= end:
            return key
    raise ValueError("Outside available periods")


def paise(rupees: str) -> int:
    if not isinstance(rupees, str) or not re.fullmatch(
        r"-?[0-9]{1,17}(?:\.[0-9]{1,2})?", rupees
    ):
        raise ValueError("Expected exact INR amount")
    whole, _, part = rupees.removeprefix("-").partition(".")
    amount = (int(whole) * 100 + int(part.ljust(2, "0"))) * (
        -1 if rupees.startswith("-") else 1
    )
    if not -(2**63) <= amount < 2**63:
        raise OverflowError("Amount exceeds storage bounds")
    return amount


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(Input):
    name: str = Field(min_length=1, max_length=100)
    dob: date | None = None
    pan: str = Field(default="", pattern="^([A-Z]{5}[0-9]{4}[A-Z])?$")
    period: Period
    residency: Literal[
        "Not specified",
        "Resident",
        "Non-resident",
        "Resident but not ordinarily resident",
    ] = "Not specified"
    sources: list[Source] = Field(default_factory=list, max_length=9)
    minutes: Literal[1, 5, 15, 30, 60] = 15
    theme: Literal["light", "dark"] = "light"
    private: bool = False

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        if not value.strip() or not value.isprintable():
            raise ValueError("Enter a name")
        return value.strip()

    @field_validator("dob")
    @classmethod
    def valid_date(cls, value: date | None) -> date | None:
        if value and not date(1900, 1, 1) <= value <= datetime.now(INDIA).date():
            raise ValueError("Invalid date of birth")
        return value

    @field_validator("sources")
    @classmethod
    def distinct(cls, values: list[Source]) -> list[Source]:
        if len(set(values)) != len(values):
            raise ValueError("Duplicate source")
        return values


class Unlock(Input):
    password: SecretStr = Field(min_length=1, max_length=256)


class Setup(Input):
    profile: Profile
    password: SecretStr = Field(min_length=12, max_length=256)


class SelectPeriod(Input):
    period: Period


class ChangePassword(Unlock):
    replacement: SecretStr = Field(min_length=12, max_length=256)
