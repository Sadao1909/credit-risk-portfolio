"""Verify and load the original UCI workbook with its two header rows."""

from hashlib import file_digest
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

import pandas as pd

SOURCE_URL = "https://archive.ics.uci.edu/static/public/350/default+of+credit+card+clients.zip"
SOURCE_SHA256 = "56c885f84457f6680f8438f02bfcdac9579323d8a94465ee5f26e32baa727602"
WORKBOOK = "default of credit card clients.xls"
REPAYMENT_COLUMNS = ("pay_0", "pay_2", "pay_3", "pay_4", "pay_5", "pay_6")
BILL_COLUMNS = tuple(f"bill_amt{i}" for i in range(1, 7))
PAYMENT_COLUMNS = tuple(f"pay_amt{i}" for i in range(1, 7))
FIELDS = (
    "id", "limit_bal", "sex", "education", "marriage", "age",
    *REPAYMENT_COLUMNS, *BILL_COLUMNS, *PAYMENT_COLUMNS, "defaulted",
)
SEVERE = "2+ months late"
LATE = "1 month late"
CURRENT = "No recorded delay"
LIMIT_BANDS = ("Under 100k", "100k to under 300k", "300k and above")


def load_source(path: Path, *, download: bool = False) -> pd.DataFrame:
    if not path.exists() and download:
        path.parent.mkdir(parents=True, exist_ok=True)
        staged = path.with_suffix(".download")
        try:
            urlretrieve(SOURCE_URL, staged)
            verify_checksum(staged)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
    verify_checksum(path)
    with ZipFile(path) as archive, archive.open(WORKBOOK) as workbook:
        data = pd.read_excel(workbook, header=1, engine="xlrd")
    data.columns = [
        "defaulted" if name == "default payment next month" else str(name).strip().lower()
        for name in data.columns
    ]
    if tuple(data.columns) != FIELDS or len(data) != 30_000:
        raise ValueError("Workbook columns or row count differ from the pinned source.")
    if data.isna().any().any() or not all(pd.api.types.is_integer_dtype(data[col]) for col in FIELDS):
        raise ValueError("Expected complete integer values in the pinned workbook.")
    if data["id"].duplicated().any() or not data["defaulted"].isin([0, 1]).all():
        raise ValueError("Client IDs must be unique and the outcome must be binary.")
    if (data["limit_bal"] <= 0).any() or (data[list(PAYMENT_COLUMNS)] < 0).any().any():
        raise ValueError("Credit limits must be positive and payment amounts nonnegative.")
    if not data[list(REPAYMENT_COLUMNS)].isin(range(-2, 10)).all().all():
        raise ValueError("Unexpected repayment status.")
    return data


def verify_checksum(path: Path) -> None:
    with path.open("rb") as archive:
        digest = file_digest(archive, "sha256").hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(f"Unexpected SHA-256 for {path.name}: {digest}")


def segment_labels(data: pd.DataFrame) -> pd.DataFrame:
    result = data.copy()
    result["repayment_band"] = CURRENT
    result.loc[result["pay_0"] == 1, "repayment_band"] = LATE
    result.loc[result["pay_0"] >= 2, "repayment_band"] = SEVERE
    result["limit_band"] = LIMIT_BANDS[0]
    result.loc[result["limit_bal"] >= 100_000, "limit_band"] = LIMIT_BANDS[1]
    result.loc[result["limit_bal"] >= 300_000, "limit_band"] = LIMIT_BANDS[2]
    return result


def profile(data: pd.DataFrame) -> dict[str, object]:
    return {
        "source_sha256": SOURCE_SHA256,
        "rows": len(data),
        "columns": len(data.columns),
        "unique_client_ids": int(data["id"].nunique()),
        "duplicate_rows_ignoring_id": int(data.drop(columns="id").duplicated().sum()),
        "nulls_by_column": {name: int(data[name].isna().sum()) for name in FIELDS},
        "undocumented_education_codes": int((~data["education"].isin([1, 2, 3, 4])).sum()),
        "undocumented_marriage_codes": int((~data["marriage"].isin([1, 2, 3])).sum()),
        "nonpositive_status_counts": {
            name: {str(code): int((data[name] == code).sum()) for code in [-2, -1, 0]}
            for name in REPAYMENT_COLUMNS
        },
        "negative_bill_counts": {name: int((data[name] < 0).sum()) for name in BILL_COLUMNS},
        "age_range": [int(data["age"].min()), int(data["age"].max())],
        "credit_limit_range_ntd": [int(data["limit_bal"].min()), int(data["limit_bal"].max())],
    }
