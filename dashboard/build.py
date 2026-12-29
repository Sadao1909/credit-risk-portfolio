"""Generate an editable, offline-refreshable PBIP from aggregate CSVs."""

import base64
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parent
PBIR = ROOT / "CreditRisk.Report"
MODEL = ROOT / "CreditRisk.SemanticModel"
DEF = PBIR / "definition"
TMDL = MODEL / "definition"
SUMMARY = ROOT.parent / "data" / "summary"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
NAVY, SLATE, BLUE, AMBER = "#172B4D", "#64748B", "#2563EB", "#B45309"
COUNT, PERCENT = "#,0", "0.0%"
SEGS = {"repayment_band": "s", "limit_band": "s"}
COLUMNS = {
    "Repayment": {"repayment_band": "s"},
    "Credit": {"limit_band": "s"},
    "Cutoff": {"cutoff": "n"},
    "Portfolio": {**SEGS, "accounts": "i", "defaults": "i", "credit_limit_ntd": "i"},
    "Risk": {**SEGS, "risk_band": "s", "accounts": "i", "defaults": "i",
             "credit_limit_ntd": "i", "expected_loss_ntd": "n", "pd_sum": "n"},
    "Policy": {**SEGS, "cutoff": "n", "portfolio_count": "i", "approved_count": "i",
               "approved_event_count": "i", "approved_expected_loss": "n"},
}
SOURCES = {"Portfolio": "portfolio.csv", "Risk": "risk.csv", "Policy": "cutoffs.csv"}
TYPES = {"s": ("string", "type text"), "i": ("int64", "Int64.Type"), "n": ("double", "type number")}
MEASURES = {
    "Portfolio": {
        "Account count": ("SUM(Portfolio[accounts])", COUNT),
        "Default count": ("SUM(Portfolio[defaults])", COUNT),
        "Observed default rate": ("DIVIDE([Default count], [Account count])", PERCENT),
        "Credit limits (NT$m)": ("DIVIDE(SUM(Portfolio[credit_limit_ntd]), 1000000)", "0.0"),
    },
    "Risk": {
        "Held-out accounts": ("SUM(Risk[accounts])", COUNT),
        "Modeled loss proxy (NT$m)": ("DIVIDE(SUM(Risk[expected_loss_ntd]), 1000000)", "0.00"),
        "Holdout PD": ("DIVIDE(SUM(Risk[pd_sum]), [Held-out accounts])", PERCENT),
        "Holdout default rate": ("DIVIDE(SUM(Risk[defaults]), [Held-out accounts])", PERCENT),
    },
    "Policy": {
        "Selected cutoff": ("COALESCE(SELECTEDVALUE(Cutoff[cutoff]), 0.20)", PERCENT),
        "Approval rate": (
            "VAR LimitPD = COALESCE(SELECTEDVALUE(Policy[cutoff]), [Selected cutoff]) "
            "RETURN CALCULATE(DIVIDE(SUM(Policy[approved_count]), SUM(Policy[portfolio_count])), "
            "KEEPFILTERS(Policy[cutoff] = LimitPD))", PERCENT,
        ),
        "Approved default rate": (
            "VAR LimitPD = COALESCE(SELECTEDVALUE(Policy[cutoff]), [Selected cutoff]) "
            "RETURN CALCULATE(DIVIDE(SUM(Policy[approved_event_count]), SUM(Policy[approved_count])), "
            "KEEPFILTERS(Policy[cutoff] = LimitPD))", PERCENT,
        ),
        "Approved loss proxy (NT$m)": (
            "VAR LimitPD = COALESCE(SELECTEDVALUE(Policy[cutoff]), [Selected cutoff]) "
            "RETURN CALCULATE(DIVIDE(SUM(Policy[approved_expected_loss]), 1000000), "
            "KEEPFILTERS(Policy[cutoff] = LimitPD))", "0.00",
        ),
    },
}


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + "\n", encoding="utf-8")


def dump(path: Path, content: dict) -> None:
    write(path, json.dumps(content, indent=2, ensure_ascii=False))


def source(table: str, types: str) -> str:
    match table:
        case "Credit":
            return '#table(type table [limit_band=text], {{"Under 100k"}, {"100k to under 300k"}, {"300k and above"}})'
        case "Repayment":
            return '#table(type table [repayment_band=text], {{"No recorded delay"}, {"1 month late"}, {"2+ months late"}})'
        case "Cutoff":
            return "#table(type table [cutoff=number], {{0.08},{0.10},{0.12},{0.15},{0.20},{0.25},{0.30},{0.40},{0.50}})"
    encoded = base64.b64encode((SUMMARY / SOURCES[table]).read_bytes()).decode("ascii")
    source_csv = f'Csv.Document(Binary.FromText("{encoded}", BinaryEncoding.Base64), [Delimiter=",", Encoding=65001])'
    return (
        f"let Source = {source_csv}, Headers = Table.PromoteHeaders(Source), "
        f'Typed = Table.TransformColumnTypes(Headers, {{{types}}}, "en-US")'
        + (' in Table.SelectRows(Typed, each [repayment_band] <> "All")' if table == "Policy" else " in Typed")
    )


def semantic_model() -> None:
    dump(MODEL / "definition.pbism", {"version": "4.2", "settings": {}})
    write(TMDL / "database.tmdl", "database\n\tcompatibilityLevel: 1606")
    write(TMDL / "model.tmdl", "model Model\n\tculture: en-US\n"
          "\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n"
          "\nannotation __PBI_TimeIntelligenceEnabled = 0\n"
          '\nannotation PBI_ProTooling = ["DevMode"]\n\n'
          + "\n".join(f"ref table {name}" for name in COLUMNS))
    for table, columns in COLUMNS.items():
        lines = [f"table {table}"]
        for measure, (dax, formatting) in MEASURES.get(table, {}).items():
            lines.extend(("", f"\tmeasure '{measure}' = {dax}", f"\t\tformatString: {formatting}"))
        for column, kind in columns.items():
            lines.extend(("", f"\tcolumn {column}", f"\t\tdataType: {TYPES[kind][0]}",
                          "\t\tsummarizeBy: none", f"\t\tsourceColumn: {column}"))
            if column == "cutoff":
                lines.append("\t\tformatString: 0%")
        types = ", ".join(f'{{"{col}", {TYPES[kind][1]}}}' for col, kind in columns.items())
        lines.extend(("", f"\tpartition {table} = m", "\t\tmode: import", f"\t\tsource = {source(table, types)}"))
        write(TMDL / "tables" / f"{table}.tmdl", "\n".join(lines))
    links = [
        f"relationship {uuid5(NAMESPACE_URL, 'credit-risk-' + fact + dimension)}\n"
        f"\tfromColumn: {fact}.{column}\n\ttoColumn: {dimension}.{column}"
        for fact in SOURCES for dimension, column in [("Repayment", "repayment_band"), ("Credit", "limit_band")]
    ]
    write(TMDL / "relationships.tmdl", "\n\n".join(links))


def literal(value: str | int | bool) -> dict:
    if isinstance(value, bool):
        serialized = str(value).lower()
    elif isinstance(value, int):
        serialized = f"{value}D"
    else:
        serialized = "'" + value.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": serialized}}}


def style(**values: object) -> list[dict]:
    return [{"properties": values}]


def color(value: str) -> dict:
    return {"solid": {"color": literal(value)}}


def field(table: str, name: str) -> dict:
    role = "Measure" if name in MEASURES.get(table, {}) else "Column"
    definition = {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}
    return {"field": {role: definition}, "queryRef": f"{table}.{name}", "nativeQueryRef": name, "active": True}


def visual(
    page: str, key: str, kind: str, title: str, box: tuple[int, int, int, int],
    roles: dict | None = None, objects: dict | None = None,
) -> None:
    vid = uuid5(NAMESPACE_URL, "credit-risk-" + page + key).hex[:20]
    x, y, width, height = box
    body = {
        "visualType": kind,
        "visualContainerObjects": {
            "title": style(show=literal(bool(title)), text=literal(title), bold=literal(True),
                           fontSize=literal(14), fontFamily=literal("Segoe UI"), fontColor=color(NAVY)),
            "background": style(show=literal(kind != "textbox"), color=color("#FFFFFF")),
            "border": style(show=literal(kind != "textbox"), color=color("#DDE4ED"), radius=literal(5)),
        },
    }
    if roles:
        body["query"] = {"queryState": {name: {"projections": values} for name, values in roles.items()}}
    if objects:
        body["objects"] = objects
    dump(DEF / "pages" / page / "visuals" / vid / "visual.json", {
        "$schema": SCHEMA + "visualContainer/2.5.0/schema.json", "name": vid,
        "position": {"x": x, "y": y, "width": width, "height": height, "z": y * 2000 + x},
        "visual": body,
    })


def text(page: str, key: str, lines: list[tuple[str, int]], box: tuple[int, int, int, int]) -> None:
    runs = [{"textRuns": [{"value": value, "textStyle": {
        "fontFamily": "Segoe UI", "fontSize": f"{size}pt", "color": NAVY if size > 16 else SLATE,
        "fontWeight": "bold" if size > 16 else "normal",
    }}]} for value, size in lines]
    visual(page, key, "textbox", "", box, objects={"general": style(paragraphs=runs)})


def cards(page: str, entries: list[tuple[str, str]]) -> None:
    for index, (table, name) in enumerate(entries):
        visual(page, f"card-{index}", "card", name, (24 + index * 332, 87, 318, 100),
               {"Data": [field(table, name)]}, {"labels": style(fontSize=literal(25),
               labelDisplayUnits=literal(1), color=color(NAVY)), "categoryLabels": style(show=literal(False))})


def slicers(page: str, cutoff: bool = False) -> None:
    entries = [("Repayment", "repayment_band", "September repayment"), ("Credit", "limit_band", "Credit limit band")]
    if cutoff:
        entries.append(("Cutoff", "cutoff", "Probability cutoff"))
    for index, (table, name, title) in enumerate(entries):
        visual(page, name, "slicer", title, (24 + index * 332, 202, 318, 72),
               {"Values": [field(table, name)]},
               {"data": style(mode=literal("Dropdown")), "header": style(show=literal(False)),
                "selection": style(singleSelect=literal(table == "Cutoff"))})


def table(page: str, key: str, title: str, box: tuple[int, int, int, int], fields: list[dict]) -> None:
    visual(page, key, "tableEx", title, box, {"Values": fields}, {"grid": style(rowPadding=literal(7))})


def report_pages() -> None:
    pages = [("portfolio", "Portfolio"), ("risk", "Risk and cutoffs")]
    for page, title in pages:
        dump(DEF / "pages" / page / "page.json", {
            "$schema": SCHEMA + "page/2.2.0/schema.json", "name": page,
            "displayName": title, "displayOption": "FitToPage", "height": 900, "width": 1360,
        })
    dump(DEF / "pages" / "pages.json", {
        "$schema": SCHEMA + "pagesMetadata/1.0.0/schema.json",
        "pageOrder": [page for page, _ in pages], "activePageName": "portfolio",
    })
    text("portfolio", "header", [("Credit card default in Taiwan", 25),
         ("UCI observed portfolio  |  April to September 2005 payment history  |  NT$", 11)], (24, 12, 1314, 67))
    cards("portfolio", [("Portfolio", name) for name in MEASURES["Portfolio"]])
    slicers("portfolio")
    visual("portfolio", "rates", "barChart", "How did default rates vary by recent repayment?",
           (24, 289, 650, 290), {"Category": [field("Repayment", "repayment_band")],
           "Y": [field("Portfolio", "Observed default rate")]}, {"dataPoint": style(fill=color(AMBER))})
    visual("portfolio", "limits", "barChart", "Which limit bands held the most credit?",
           (688, 289, 650, 290), {"Category": [field("Credit", "limit_band")],
           "Y": [field("Portfolio", "Credit limits (NT$m)")]}, {"dataPoint": style(fill=color(BLUE))})
    table("portfolio", "counts", "How many accounts and defaults support each comparison?",
          (24, 593, 1314, 245), [field("Portfolio", "repayment_band"), field("Portfolio", "limit_band"),
          *[field("Portfolio", name) for name in MEASURES["Portfolio"]]])
    text("portfolio", "foot", [("Default is the source's next-month outcome. The credit limit measures available credit.", 11)],
         (24, 849, 1314, 31))
    text("risk", "header", [("Risk bands and approval scenarios", 25),
         ("7,500 held-out accounts  |  Calibrated gradient boosting  |  45% assumed loss severity", 11)], (24, 12, 1314, 67))
    cards("risk", [("Risk", "Held-out accounts"), ("Risk", "Modeled loss proxy (NT$m)"),
                   ("Policy", "Approval rate"), ("Policy", "Approved loss proxy (NT$m)")])
    slicers("risk", cutoff=True)
    visual("risk", "bands", "columnChart", "Where is modeled loss concentrated?",
           (24, 289, 650, 254), {"Category": [field("Risk", "risk_band")],
           "Y": [field("Risk", "Modeled loss proxy (NT$m)")]}, {"dataPoint": style(fill=color(AMBER))})
    table("risk", "mix", "How do estimated and observed risk compare by band?",
          (688, 289, 650, 254), [field("Risk", "risk_band"), field("Risk", "Held-out accounts"),
          field("Risk", "Holdout PD"), field("Risk", "Holdout default rate")])
    table("risk", "scenarios", "How does changing the cutoff affect approvals and modeled loss?",
          (24, 557, 1314, 281), [field("Policy", "cutoff"), field("Policy", "Approval rate"),
          field("Policy", "Approved default rate"), field("Policy", "Approved loss proxy (NT$m)")])
    text("risk", "foot", [("Cards start at a 20% cutoff. The comparison table keeps all thresholds visible. Loss uses credit limits as exposure proxies.", 11)],
         (24, 849, 1314, 31))


def report() -> None:
    dump(ROOT / "CreditRisk.pbip", {"version": "1.0", "artifacts": [{"report": {"path": PBIR.name}}]})
    dump(PBIR / "definition.pbir", {"version": "4.0", "datasetReference": {
        "byPath": {"path": "../" + MODEL.name},
    }})
    dump(DEF / "version.json", {"$schema": SCHEMA + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    theme = "CreditRisk-Minimalist-Consulting.json"
    dump(PBIR / "StaticResources" / "RegisteredResources" / theme, {
        "name": "Credit Risk Minimalist Consulting", "dataColors": [BLUE, SLATE, "#8BA6CC", AMBER],
        "foreground": NAVY, "background": "#FFFFFF", "tableAccent": BLUE, "bad": AMBER,
    })
    version = {"visual": "2.16.0", "report": "3.5.0", "page": "2.4.0"}
    dump(DEF / "report.json", {
        "$schema": SCHEMA + "report/3.5.0/schema.json",
        "themeCollection": {
            "baseTheme": {"name": "Fluent2-CY26SU12", "type": "SharedResources", "reportVersionAtImport": version},
            "customTheme": {"name": theme, "type": "RegisteredResources", "reportVersionAtImport": version},
        },
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources", "items": [
                {"name": "Fluent2-CY26SU12", "path": "BaseThemes/Fluent2-CY26SU12.json", "type": "BaseTheme"},
            ]},
            {"name": "RegisteredResources", "type": "RegisteredResources", "items": [
                {"name": theme, "path": theme, "type": "CustomTheme"},
            ]},
        ],
        "settings": {"useEnhancedTooltips": True, "exportDataMode": "AllowSummarized"},
    })
    report_pages()


if __name__ == "__main__":
    semantic_model()
    report()
