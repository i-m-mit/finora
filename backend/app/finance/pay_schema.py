"""External payroll contracts. Money enters as rupee strings only."""

from datetime import date
from typing import Literal

from pydantic import Field, SecretStr

from app.domain import Input, Period
from app.finance.schemas import Identifier, Money, Name, Revision

EARNINGS = (
    "Basic salary",
    "HRA",
    "Special allowance",
    "Other allowances",
    "Bonus",
    "Incentives",
    "Arrears",
    "Reimbursements",
)
DEDUCTIONS = ("Employee PF", "Professional tax", "TDS", "Other deductions")
SLIP = (
    *EARNINGS,
    "Gross salary",
    *DEDUCTIONS,
    "Total deductions",
    "Net salary",
    "Employer PF",
)
QUARTERS = ("Q1 TDS", "Q2 TDS", "Q3 TDS", "Q4 TDS")
CERT = (
    "Gross salary",
    "Prior salary included",
    "Prior TDS included",
    "Exempt allowances",
    "Income chargeable under salary",
    "Standard deduction",
    "Professional tax",
    "Other income",
    "Eligible deductions",
    "Taxable income",
    "Tax calculated",
    "Rebate",
    "Surcharge",
    "Health and education cess",
    "Tax payable",
    "TDS",
    *QUARTERS,
)
OTHER = ("Amount paid", "TDS", *QUARTERS)
FIELDS: dict[str, tuple[str, ...]] = {
    "Payslip": SLIP,
    "Form 16 Part A": OTHER,
    "Form 16 Part B": CERT,
    "Form 16": CERT,
    "Form 16A": OTHER,
    "Form 130": CERT,
    "Form 131": OTHER,
    "Government record": ("Gross salary", "TDS", *QUARTERS),
    "Non-salary government record": OTHER,
    "Deduction proof": ("Eligible deductions",),
}
IDENTITY = (
    "Employer",
    "TAN",
    "Employee",
    "Employee ID",
    "PAN",
    "Year",
    "From",
    "Through",
    "Certificate number",
)


class Employer(Input):
    employer: Identifier | None = None
    id: Identifier | None = None
    name: Name
    tan: str = Field(default="", pattern="^([A-Z]{4}[0-9]{5}[A-Z])?$")
    employee_id: str = Field(default="", max_length=100)
    starts: date
    ends: date | None = None


class ReadPay(Input):
    version: Identifier
    password: SecretStr = Field(default=SecretStr(""), max_length=256)
    force_ocr: bool = False


class PayRecord(Input):
    employer: Identifier
    employer_revision: Identifier
    period: Period
    kind: Name
    day: date
    values: dict[str, Money] = Field(max_length=50)
    identity: dict[str, str] = Field(default_factory=dict, max_length=10)
    prior: list[Identifier] = Field(default_factory=list, max_length=30)
    note: str = Field(default="", max_length=500)
    source: ReadPay | None = None
    replaces: Identifier | None = None
    reviewed: Literal[True]


class PayLink(Revision):
    slip: Identifier
    confirm: Literal[True]
