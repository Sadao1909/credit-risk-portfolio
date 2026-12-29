"""Load the pinned UCI snapshot into BigQuery and reconcile SQL to Python."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import re

from google.api_core.exceptions import NotFound
from google.cloud import bigquery
import pandas as pd

from credit_risk.model import CUTOFFS, LGD
from credit_risk.source import FIELDS

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 128 * 1024 * 1024
PROJECT = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
LOCATION = re.compile(r"[A-Za-z0-9-]+")


def render_sql(name: str, project: str, location: str) -> str:
    file = ROOT / "sql" / f"{name}.sql"
    return file.read_text(encoding="utf-8").replace(
        "{{project}}", project,
    ).replace("{{location}}", location)


def load_snapshot(
    client: bigquery.Client, table_id: str, source: Path, schema: list[bigquery.SchemaField],
) -> None:
    with source.open("rb") as file:
        digest = file_digest(file, "sha256").hexdigest()[:48]
    try:
        destination = client.get_table(table_id)
    except NotFound:
        destination = bigquery.Table(table_id, schema=schema)
        destination.labels = {"source_sha256_prefix": digest}
        client.create_table(destination, exists_ok=True)
        destination = client.get_table(table_id)
    if destination.labels.get("source_sha256_prefix") != digest:
        raise RuntimeError(f"Existing snapshot differs from the local file: {table_id}")
    if destination.num_rows:
        return
    config = bigquery.LoadJobConfig(
        schema=schema, source_format=bigquery.SourceFormat.CSV, skip_leading_rows=1,
        write_disposition=bigquery.WriteDisposition.WRITE_EMPTY, max_bad_records=0,
    )
    with source.open("rb") as file:
        client.load_table_from_file(file, table_id, job_config=config).result()


def query(
    client: bigquery.Client, sql: str, parameters: list | None = None,
) -> tuple[bigquery.QueryJob, list[dict]]:
    config = bigquery.QueryJobConfig(
        use_query_cache=False, maximum_bytes_billed=MAX_BYTES, query_parameters=parameters or [],
    )
    job = client.query(sql, job_config=config)
    return job, [dict(row.items()) for row in job.result()]


def compare(actual: list[dict], csv: Path, keys: list[str]) -> int:
    expected = pd.read_csv(csv).sort_values(keys).reset_index(drop=True)
    values = pd.DataFrame(actual).loc[:, expected.columns].sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(
        expected, values, check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-8,
    )
    return len(expected)


def benchmark(client: bigquery.Client, raw: str) -> dict[str, object]:
    wide = ", ".join(FIELDS)
    narrow = "id, limit_bal, pay_0, defaulted"
    evidence: dict[str, object] = {}
    projected = []
    for name, columns in (("full_projection", wide), ("four_column_projection", narrow)):
        sql = f"SELECT {columns} FROM `{raw}.applications` ORDER BY id"
        estimate = client.query(sql, job_config=bigquery.QueryJobConfig(
            dry_run=True, use_query_cache=False, maximum_bytes_billed=MAX_BYTES,
        ))
        job = client.query(sql, job_config=bigquery.QueryJobConfig(
            use_query_cache=False, maximum_bytes_billed=MAX_BYTES,
        ))
        rows = job.result(max_results=1, timeout=120)
        sample = next(iter(rows))
        projected.append((
            rows.total_rows,
            sample["id"], sample["limit_bal"], sample["pay_0"], sample["defaulted"],
        ))
        evidence[name] = {
            "dry_run_bytes": estimate.total_bytes_processed, "scanned_bytes": job.total_bytes_processed,
            "billed_bytes": job.total_bytes_billed, "cache_hit": job.cache_hit,
            "output_rows": rows.total_rows,
        }
    if projected[0][0] != 30_000 or projected[0] != projected[1]:
        raise RuntimeError("Projection changed the output row count or first account's reporting fields.")
    return evidence


def run(project: str, location: str) -> None:
    if not PROJECT.fullmatch(project) or not LOCATION.fullmatch(location):
        raise ValueError("A valid GCP project ID and BigQuery location are required.")
    client = bigquery.Client(project=project, location=location)
    raw = f"{project}.credit_risk_raw"
    local, summaries = ROOT / "data" / "local", ROOT / "data" / "summary"
    query(client, render_sql("01_load_and_schema", project, location))
    load_snapshot(client, f"{raw}.applications", local / "applications.csv", [
        bigquery.SchemaField(name, "INTEGER", mode="REQUIRED") for name in FIELDS
    ])
    load_snapshot(client, f"{raw}.holdout_probabilities", local / "holdout_probabilities.csv", [
        bigquery.SchemaField("id", "INTEGER", mode="REQUIRED"),
        bigquery.SchemaField("pd", "FLOAT", mode="REQUIRED"),
    ])
    query(client, render_sql("02_cleaning", project, location))
    lgd = bigquery.ScalarQueryParameter("lgd", "FLOAT64", LGD)
    cutoffs = bigquery.ArrayQueryParameter("cutoffs", "FLOAT64", list(CUTOFFS))
    evidence: dict[str, object] = {"engine": "Google BigQuery (GoogleSQL)", "maximum_bytes_billed": MAX_BYTES}
    _, grain = query(client, render_sql("04_reconcile_grain", project, location))
    if grain != [{
        "raw_rows": 30_000, "raw_ids": 30_000, "clean_rows": 30_000, "holdout_rows": 7_500,
        "holdout_ids": 7_500, "invalid_holdout_rows": 0,
    }]:
        raise RuntimeError(f"Unexpected warehouse grain validation: {grain}")
    evidence["grains"] = grain[0]
    segments = ["repayment_band", "limit_band"]
    for name, sql, keys, parameters in (
        ("portfolio", "03_analysis", segments, []),
        ("risk", "04_reconcile_risk", [*segments, "risk_band"], [lgd]),
        ("cutoffs", "04_reconcile_cutoffs", [*segments, "cutoff"], [lgd, cutoffs]),
    ):
        job, rows = query(client, render_sql(sql, project, location), parameters)
        evidence[name] = {
            "cells_by_key": compare(rows, summaries / f"{name}.csv", keys),
            "scanned_bytes": job.total_bytes_processed,
        }
    evidence["benchmark"] = benchmark(client, raw)
    (summaries / "bigquery-evidence.json").write_text(
        json.dumps(evidence, indent=2) + "\n", encoding="utf-8",
    )
    print(json.dumps(evidence, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--location", required=True)
    args = parser.parse_args()
    run(args.project, args.location)


if __name__ == "__main__":
    main()
