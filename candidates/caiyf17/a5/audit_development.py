"""Profile a bounded Development split and guard the intake input boundary.

This tool deliberately refuses any non-Development row. It never opens the
course's held-out file and emits counts/IDs, not complaint narratives.
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


ALLOWED_INTAKE_INPUTS = {
    "consumer_complaint_narrative",
}
REQUIRED_COLUMNS = {
    "course_record_id", "case_id", "dataset_split", "product", "issue",
    "sub_product", "sub_issue", "consumer_complaint_narrative", "word_count",
    "label_status", "routing_destination", "human_review_required", "fraud_indicator",
}
TARGET_COLUMNS = {"issue", "routing_destination", "human_review_required"}


def check_boundary(input_columns, target_column):
    """Fail closed on unsupported inputs and direct target leakage."""
    inputs = set(input_columns)
    if not inputs:
        raise ValueError("at least one model input column is required")
    if target_column in inputs:
        raise ValueError(f"target leakage: {target_column} is also an input")
    unsafe = sorted(inputs - ALLOWED_INTAKE_INPUTS)
    if unsafe:
        raise ValueError(f"not approved as intake input: {unsafe}")
    if target_column not in TARGET_COLUMNS:
        raise ValueError(f"target column not available to this bounded audit: {target_column}")


def profile_development(csv_path, product, input_columns, target_column,
                        scope_issue="Billing disputes"):
    check_boundary(input_columns, target_column)
    counts = Counter()
    statuses = Counter()
    review = Counter()
    route_review = Counter()
    fraud_route = Counter()
    lengths = []
    missing = Counter()
    narrative_ids = defaultdict(list)
    seen_record_ids = set()
    seen_case_ids = set()
    rows_scanned = 0

    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        absent = sorted(REQUIRED_COLUMNS - set(reader.fieldnames or []))
        if absent:
            raise ValueError(f"missing required columns: {absent}")
        for row in reader:
            rows_scanned += 1
            if row["dataset_split"] != "Development":
                raise ValueError(
                    f"non-Development row at input line {rows_scanned + 1}: "
                    f"{row['dataset_split']!r}"
                )
            record_id = row["course_record_id"]
            case_id = row["case_id"]
            if record_id in seen_record_ids or case_id in seen_case_ids:
                raise ValueError(f"duplicate record or case ID at {record_id}")
            seen_record_ids.add(record_id)
            seen_case_ids.add(case_id)
            if product and row["product"] != product:
                continue
            if scope_issue and row["issue"] != scope_issue:
                continue
            counts[row[target_column] or "<blank>"] += 1
            statuses[row["label_status"] or "<blank>"] += 1
            review[row["human_review_required"] or "<blank>"] += 1
            route_review[(row["routing_destination"], row["human_review_required"])] += 1
            fraud_route[(row["fraud_indicator"], row["routing_destination"])] += 1
            for key in ("sub_product", "sub_issue", "consumer_complaint_narrative"):
                if not row[key].strip():
                    missing[key] += 1
            narrative = row["consumer_complaint_narrative"].strip()
            if narrative:
                narrative_ids[narrative].append(record_id)
            try:
                lengths.append(int(row["word_count"]))
            except ValueError as exc:
                raise ValueError(f"invalid word_count at {record_id}") from exc

    total = sum(counts.values())
    if not total:
        raise ValueError(f"no rows selected for product {product!r}, issue {scope_issue!r}")
    duplicates = [ids for ids in narrative_ids.values() if len(ids) > 1]
    duplicates.sort(key=lambda ids: ids[0])
    return {
        "split_checked": "Development only",
        "rows_scanned": rows_scanned,
        "product_filter": product or "all",
        "issue_scope_filter": scope_issue or "all",
        "selected_rows": total,
        "input_columns": list(input_columns),
        "target_column": target_column,
        "target_counts": dict(sorted(counts.items())),
        "target_class_count": len(counts),
        "classes_under_50": sum(n < 50 for n in counts.values()),
        "rows_in_classes_under_50": sum(n for n in counts.values() if n < 50),
        "label_status_counts": dict(sorted(statuses.items())),
        "human_review_counts": dict(sorted(review.items())),
        "route_review_counts": [
            {"routing_destination": route, "human_review_required": flag, "count": n}
            for (route, flag), n in sorted(route_review.items())
        ],
        "fraud_indicator_route_counts": [
            {"fraud_indicator": flag, "routing_destination": route, "count": n}
            for (flag, route), n in sorted(fraud_route.items())
        ],
        "missing_counts": dict(sorted(missing.items())),
        "word_count_le_20": sum(n <= 20 for n in lengths),
        "word_count_ge_500": sum(n >= 500 for n in lengths),
        "exact_duplicate_narrative_groups": duplicates,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", help="Development CSV only")
    parser.add_argument("--product", default="Credit card")
    parser.add_argument("--scope-issue", default="Billing disputes",
                        help="Source-issue filter for this development audit; not a model input")
    parser.add_argument("--inputs", nargs="+", default=["consumer_complaint_narrative"])
    parser.add_argument("--target", default="routing_destination")
    parser.add_argument("--output", required=True, help="Path for profile JSON")
    args = parser.parse_args()
    try:
        result = profile_development(args.csv_path, args.product, args.inputs,
                                     args.target, args.scope_issue)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Audit stopped: {exc}\n")
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Profiled {result['selected_rows']} Development records; wrote {output}")


if __name__ == "__main__":
    main()
