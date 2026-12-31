"""External amounts are exact INR strings on input; responses use paise strings."""

from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, SecretStr, StringConstraints, model_validator

from app.domain import Input, Period, paise, period_for

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
Money = Annotated[str, Field(max_length=22)]
Treatment = Literal[
    "Expense",
    "Income",
    "Refund",
    "Investment",
    "Redemption",
    "Transfer",
    "Card payment",
    "Adjustment",
    "Loan received",
    "Loan repayment",
    "EMI instalment",
    "EMI conversion",
    "Reimbursement",
    "Reversal",
    "Unclassified",
]
Metric = Literal[
    "Income",
    "Expenditure",
    "Cash flow",
    "Investments",
    "Review",
    "Bank balances",
    "Card outstanding",
]
CATEGORIES = {
    "Income": [
        "Salary",
        "Bonus",
        "Interest",
        "Dividends",
        "Rental income",
        "Freelancing",
        "Business income",
        "Other income",
    ],
    "Expenses": [
        "Groceries",
        "Dining",
        "Shopping",
        "Rent",
        "Utilities",
        "Travel",
        "Fuel",
        "Healthcare",
        "Insurance",
        "Entertainment",
        "Subscriptions",
        "Education",
        "Personal care",
        "Taxes",
        "Bank charges",
        "Interest expenses",
        "Miscellaneous",
    ],
    "Investments": [
        "Mutual funds",
        "Stocks",
        "Fixed deposits",
        "PPF",
        "EPF",
        "NPS",
        "Other investments",
    ],
    "Transfers and adjustments": [
        "Own account transfer",
        "Credit card payment",
        "Loan received",
        "Loan repayment",
        "Refund",
        "Reimbursement",
        "Cash withdrawal",
        "Cash deposit",
        "Gift",
        "Reversal",
        "Unknown",
    ],
}


class Problem(ValueError):
    """A safe, user-facing domain error."""


def amount(value: str) -> int:
    try:
        result = paise(value)
        if result == -(2**63):
            raise OverflowError
        return result
    except (ValueError, OverflowError):
        raise Problem(
            "Enter an INR amount with at most two decimal places, without separators."
        ) from None


def period(day: date) -> str:
    try:
        return period_for(day)
    except ValueError:
        raise Problem(
            "Date outside the supported years (01/04/2025 to 31/03/2027)."
        ) from None


class Account(Input):
    name: Name
    institution: Name
    kind: Literal["Bank", "Card"]
    suffix: str = Field(pattern=r"^[0-9]{4}$")
    opened: date
    opening: Money = "0"
    account_type: Name = "Savings"
    credit_limit: Money | None = None
    statement_date: date | None = None
    due_date: date | None = None
    minimum_due: Money | None = None
    total_due: Money | None = None
    archived: bool = False
    version: int = 0

    @model_validator(mode="after")
    def validate_account(self) -> Self:
        if self.kind == "Bank" and any(
            v is not None
            for v in (
                self.credit_limit,
                self.minimum_due,
                self.total_due,
                self.statement_date,
                self.due_date,
            )
        ):
            raise Problem("Card details require a credit card account.")
        if self.kind == "Card":
            for field in (self.credit_limit, self.minimum_due, self.total_due):
                if field is not None and amount(field) < 0:
                    raise Problem("Credit limit and amounts due must be nonnegative.")
            if (
                self.minimum_due
                and self.total_due
                and amount(self.minimum_due) > amount(self.total_due)
            ):
                raise Problem("Minimum due cannot exceed total due.")
            if (
                self.statement_date
                and self.due_date
                and self.due_date < self.statement_date
            ):
                raise Problem("The payment due date cannot precede the statement date.")
        return self


class Split(Input):
    category: Name
    amount: Money


class Entry(Input):
    account: int = Field(gt=0)
    day: date
    description: Description
    reference: str = Field(default="", max_length=150)
    notes: str = Field(default="", max_length=1000)
    treatment: Treatment
    amount: Money
    interest: Money = "0"
    fees: Money = "0"
    splits: list[Split] = Field(min_length=1, max_length=40)

    def checked(self) -> int:
        signed = amount(self.amount)
        if (
            not signed
            or any(amount(s.amount) <= 0 for s in self.splits)
            or sum(amount(s.amount) for s in self.splits) != abs(signed)
        ):
            raise Problem(
                "Use positive splits that add up exactly to the transaction amount."
            )
        if (
            self.treatment
            in (
                "Income",
                "Refund",
                "Redemption",
                "Loan received",
                "Reimbursement",
                "EMI conversion",
            )
            and signed < 0
        ) or (
            self.treatment
            in ("Expense", "Investment", "Loan repayment", "EMI instalment")
            and signed > 0
        ):
            raise Problem("The direction does not match the accounting treatment.")
        interest, fees = amount(self.interest), amount(self.fees)
        if self.treatment in ("Loan repayment", "EMI instalment"):
            if (
                len(self.splits) != 1
                or min(interest, fees) < 0
                or interest + fees > abs(signed)
            ):
                raise Problem(
                    "Use one principal category and nonnegative charges within the payment."
                )
        elif interest or fees:
            raise Problem("Only loan or EMI payments can include separate charges.")
        return signed


class Manual(Entry):
    request_id: UUID
    version: int | None = None


class Reversal(Input):
    version: int
    reason: Name


class DashboardFilters(Input):
    period: Period
    account: int | None = Field(default=None, gt=0, lt=2**63)
    start: date | None = None
    end: date | None = None
    category: str = Field(default="", max_length=100)


class Filters(DashboardFilters):
    matched_only: bool = False
    reversed_only: bool = False
    query: str = Field(default="", max_length=150)
    treatment: Treatment | None = None
    metric: Metric | None = None
    month: str = ""
    sort: Literal["Newest", "Oldest", "Highest", "Lowest"] = "Newest"
    page: int = Field(default=1, ge=1, le=1000000)
    size: int = Field(default=25, ge=1, le=100)


class Mapping(Input):
    day: int
    description: int
    amount: int | None = None
    debit: int | None = None
    credit: int | None = None
    direction: int | None = None
    balance: int | None = None
    reference: int | None = None
    value_date: int | None = None
    date_format: Literal["DMY", "MDY", "YMD"] = "DMY"
    reverse: bool = False
    invert: bool = False
    opening: Money | None = None
    closing: Money | None = None


Identifier = Annotated[int, Field(gt=0, lt=2**63)]


class FileInput(Input):
    version: Identifier | None = None
    filename: Name | None = None
    data: str = Field(default="", max_length=16_000_000)
    password: SecretStr = Field(default=SecretStr(""), max_length=256)
    force_ocr: bool = False


class Upload(FileInput):
    document: Identifier | None = None
    account: Identifier | None = None
    title: Name
    category: Name
    institution: str = Field(default="", max_length=100)
    employer: str = Field(default="", max_length=100)
    month: str = Field(pattern=r"^202[5-7]-(0[1-9]|1[0-2])$")


class DocumentChange(Input):
    action: Literal["rename", "delete", "restore"]
    title: Name | None = None
    confirm: bool = False


class PreviewFile(FileInput):
    page: int = Field(default=1, le=50, ge=1)


class Undo(Input):
    reason: Name
    confirm: bool


class Import(FileInput):
    account: Identifier
    start: date | None = None
    end: date | None = None
    decisions: dict[int, Identifier | Literal["new", "exclude"]] = Field(
        default_factory=dict, max_length=5000
    )
    reviewed: bool = False
    header: int = Field(default=1, ge=1, le=100)
    mapping: Mapping | None = None
    corrections: dict[int, dict[str, str]] = Field(
        default_factory=dict, max_length=5000
    )
    remember: bool = True
    confirm: str | None = None


class Revision(Input):
    event: Identifier
    version: Identifier


class Rule(Input):
    rule: Identifier | None = None
    version: Identifier | None = None
    mode: Literal["Merchant", "Contains", "Exact", "Reference"]
    pattern: Description
    direction: Literal["Debit", "Credit"]
    category: Name
    treatment: Treatment
    automatic: bool = False
    enabled: bool = True


class Classification(Input):
    items: list[Revision] = Field(min_length=1, max_length=100)
    treatment: Treatment
    category: Name
    remember: bool = False


class Flag(Revision):
    flagged: bool


class Candidates(Revision):
    search: str = Field(default="", max_length=150)
    page: int = Field(default=1, le=1000000, ge=1)


class Match(Input):
    first: Revision
    second: Revision
    kind: Literal[
        "Transfer",
        "Card payment",
        "Refund",
        "Reimbursement",
        "Reversal",
        "EMI conversion",
    ]
    confirm: bool
