"""All fixtures are invented, labelled examples, not official templates."""

from io import BytesIO

import pytest
from reportlab.pdfgen.canvas import Canvas

from app.finance.pay_schema import CERT
from tests.test_documents import pdf
from tests.test_finance import API, query, send
from tests.test_finance import user as user
from tests.test_finance import workspace as workspace
from tests.test_salary import PAY, TY, job, original, record, reject, report


def test_combined_pdf_and_prior_pay(user):
    c = user
    a = job(c, ends="2025-04-30")
    b = job(c, "Second Employer", "2025-05-01")
    first = send(c, "pay", **record(a))["id"]
    second = send(c, "pay", **record(b, day="2025-05-31"))["id"]
    raw = BytesIO()
    doc = Canvas(raw)
    for lines in [
        [
            "Form No. 16 - Part A",
            "Employee: Example Person",
            "Employer: Second Employer",
            "TAN: ABCD12345A",
            "PAN: ABCDE1234F",
            "Financial year: 2025-26",
            "From: 01/05/2025",
            "Through: 31/03/2026",
            "Q1 TDS: 21000",
            "Q2 TDS: 0",
            "Q3 TDS: 0",
            "Q4 TDS: 0",
            "TDS: 21000",
        ],
        [
            "Form 16 Part B",
            "Gross salary: 2,00,000",
            "Previous employer salary: 100000",
            "Previous employer TDS: 10000",
            "Exempt allowances: 2500",
            "Income chargeable under salary: 180000",
            "Standard deduction: 17500",
            "Professional tax: 0",
            "Other income: 50",
            "Eligible deductions: 1250",
            "Taxable income: 178800",
            "Tax calculation: 20000",
            "Rebate: 0",
            "Surcharge: 0",
            "Cess: 800",
            "Tax payable: 20800",
        ],
    ]:
        for i, line in enumerate(lines):
            doc.drawString(24, 790 - 25 * i, line)
        doc.showPage()
    doc.save()
    src = {"version": original(c, raw.getvalue())}
    read = send(c, "pay/read", **src)
    assert read["kind"] == "Form 16" and read["lines"][-1]["page"] == 2
    assert set(read["values"]) == set(CERT)
    assert read["identity"]["Employer"] == "Second Employer"
    body = record(
        b,
        "Form 16",
        read["values"],
        "2026-03-31",
        identity=read["identity"],
        source=src,
        prior=[a["employer"]],
    )
    reject(c, "pay", **{**body, "prior": [b["employer"]]})
    form = send(c, "pay", **body)["id"]
    proof = send(
        c, "pay", **record(b, "Deduction proof", {"Eligible deductions": "1000"})
    )["id"]
    govt = send(
        c,
        "pay",
        **record(b, "Government record", {"TDS": "9900", "Gross salary": "100000"}),
    )["id"]
    data = report(c)
    assert (
        data["totals"]["Gross salary"] == "20000000"
        and query(c)["metrics"]["Income"] == "0"
    )
    assert data["records"][-1]["identity"]["PAN"] == "•••34F"
    assert c.get(API + f"/pay/{form}").json()["identity"]["PAN"] == "ABCDE1234F"
    checks = data["jobs"][1]["checks"]

    def diff(field, right):
        row = next(
            x
            for x in checks
            if x["field"] == field and x["right"]["sources"] == [right]
        )
        assert row["left"]["sources"] == [form]
        return row["difference"]

    assert diff("Prior salary included", first) == "0"
    assert diff("Gross salary", second) == "0"
    assert diff("TDS", second) == "100000"
    assert diff("TDS", govt) == "110000"
    assert diff("Deductions", proof) == "25000"
    reject(c, "pay", **record(b, "Form 16 Part B", {"Gross salary": "1"}))
    reject(
        c,
        "pay",
        **record(a, "Form 16", {"Gross salary": "1", "Prior salary included": "2"}),
    )


@pytest.mark.parametrize(
    "kind", ["Form 16 Part A", "Form 16 Part B", "Form 16A", "Form 130", "Form 131"]
)
def test_separate_certificates_and_year_guards(user, kind):
    c = user
    j = job(c)
    newer = kind.startswith("Form 13")
    src = {
        "version": original(
            c, pdf([kind, "TDS: 100", "Certificate number: TEST", "Tax year: 2024-25"])
        )
    }
    read = send(c, "pay/read", **src)
    assert read["kind"] == kind
    body = record(j, kind, read["values"], identity=read["identity"], source=src)
    other = {**body, "period": TY, "day": "2026-04-01"}
    reject(c, "pay", **(body if newer else other))
    send(c, "pay", **(other if newer else body))
    data = report(c, TY if newer else body["period"])
    assert data["totals"] == {} and "Printed year" in data["records"][0]["issues"][0]
    if kind in ("Form 16A", "Form 131"):
        assert all(
            "non-salary" in x["left"]["label"] for x in data["jobs"][0]["checks"]
        )


def test_parts_and_quarterly_evidence(user):
    j = job(user)
    send(user, "pay", **record(j))
    send(
        user,
        "pay",
        **record(
            j,
            "Form 16 Part A",
            {"TDS": "10000", "Amount paid": PAY["Gross salary"], "Q1 TDS": "10000"},
        ),
    )
    send(
        user,
        "pay",
        **record(
            j, "Form 16 Part B", {"TDS": "9000", "Gross salary": PAY["Gross salary"]}
        ),
    )
    for day in ["2025-04-30", "2025-07-31"]:
        send(
            user,
            "pay",
            **record(j, "Form 16A", {"TDS": "50", "Amount paid": "500"}, day),
        )
    send(
        user,
        "pay",
        **record(
            j, "Non-salary government record", {"TDS": "100", "Amount paid": "1000"}
        ),
    )
    reject(user, "pay", **record(j, "Form 16", {"TDS": "10000"}))
    checks = report(user)["jobs"][0]["checks"]
    assert any(
        x["right"]["label"] == "Employer slips · quarter" and x["difference"] == "0"
        for x in checks
    )
    assert (
        next(x for x in checks if x["field"] == "TDS across parts")["difference"]
        == "-100000"
    )
    assert (
        next(x for x in checks if x["field"] == "Quarterly TDS")["difference"] is None
    )
    assert [x["difference"] for x in checks if "non-salary" in x["left"]["label"]] == [
        "0",
        "0",
    ]


def test_identity_proof_aggregation_and_review(user):
    j = job(user, tan="TEST12345A")
    send(
        user,
        "pay",
        **record(
            j,
            "Form 16",
            {
                "Eligible deductions": "2600",
                "Gross salary": "9000",
                "Prior salary included": "1000",
            },
            identity={"Employer": "Other", "TAN": "ABCD12345A", "Year": "2024-2025"},
        ),
    )
    receipts = [
        send(
            user,
            "pay",
            **record(j, "Deduction proof", {"Eligible deductions": value}, note=note),
        )["id"]
        for value, note in [("1200", "Receipt A"), ("1400", "Receipt B")]
    ]
    data = report(user)
    issues = data["records"][0]["issues"]
    assert len(issues) == 4 and "TEST12345A" in issues[1] and "ABCD12345A" in issues[1]
    check = next(x for x in data["jobs"][0]["checks"] if x["field"] == "Deductions")
    assert check["difference"] == "0" and check["right"]["sources"] == receipts
    send(user, f"pay/{receipts[0]}/withdraw", reason="Unrelated", confirm=True)
    assert (
        next(
            x for x in report(user)["jobs"][0]["checks"] if x["field"] == "Deductions"
        )["difference"]
        == "120000"
    )
