import argparse
import sys

from pathlib import Path

from preprocessing.runtime.verify_licenses import (
    LICENSE_PATH,
    LicenseValidationError,
    get_distribution_blockers,
    load_licenses,
    validate_licenses,
)


def generate_attributions(data):
    validate_licenses(data)

    team_blockers = get_distribution_blockers(
        data,
        "team",
    )

    public_blockers = get_distribution_blockers(
        data,
        "public",
    )

    lines = [
        "# PhotoCycle Data Attribution",
        "",
        f"Package: {data['package_name']}",
        "",
        f"Review date: {data['reviewed_at']}",
        "",
        "## Distribution review",
        "",
        (
            "- Team distribution: "
            + (
                "NOT APPROVED"
                if team_blockers
                else "APPROVED"
            )
        ),
        (
            "- Public distribution: "
            + (
                "NOT APPROVED"
                if public_blockers
                else "APPROVED"
            )
        ),
        "",
        "This document records project review status.",
        "It does not independently establish legal permission.",
        "",
        "## Data sources",
        "",
    ]

    source_files = {}

    for record in data["files"]:
        for source_id in record["source_ids"]:
            source_files.setdefault(
                source_id,
                [],
            ).append(record["path"])

    for source_id in sorted(source_files):
        source = data["sources"][source_id]

        lines.extend([
            f"### {source['provider']}",
            "",
            f"- Source ID: {source_id}",
            f"- Dataset: {source['dataset']}",
            (
                "- License: "
                + (source.get("license") or "Pending")
            ),
            (
                "- License status: "
                + source["license_status"]
            ),
            (
                "- Legal review status: "
                + source["legal_review_status"]
            ),
        ])

        for key, label in (
            ("source_url", "Source URL"),
            ("terms_url", "Terms URL"),
            ("license_url", "License URL"),
        ):
            value = source.get(key)

            if value:
                lines.append(
                    f"- {label}: {value}"
                )

        lines.extend([
            "",
            "**Attribution**",
            "",
            source["attribution"],
            "",
            "**Related files**",
            "",
        ])

        for path in sorted(source_files[source_id]):
            lines.append(f"- `{path}`")

        lines.extend([
            "",
            "**Pending items**",
            "",
        ])

        pending_items = source["pending_items"]

        if pending_items:
            for item in pending_items:
                lines.append(f"- {item}")
        else:
            lines.append("- None recorded.")

        lines.append("")

    lines.extend([
        "## File processing information",
        "",
    ])

    for record in data["files"]:
        lines.extend([
            f"### `{record['path']}`",
            "",
            f"- Processing: {record['processing']}",
            (
                "- Sources: "
                + ", ".join(record["source_ids"])
            ),
            (
                "- Team distribution: "
                + record["team_distribution"]
            ),
            (
                "- Public distribution: "
                + record["public_distribution"]
            ),
            "",
        ])

    lines.extend([
        "## Notice",
        "",
        "Generated from runtime_licenses.json.",
        "This document is not a replacement for applicable",
        "license texts, attribution requirements, or",
        "required legal approvals.",
        "",
    ])

    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate runtime data attributions."
    )

    parser.add_argument(
        "--licenses",
        type=Path,
        default=LICENSE_PATH,
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )

    args = parser.parse_args(argv)

    try:
        data = load_licenses(args.licenses)

        content = generate_attributions(data)

        args.output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with args.output.open(
            "x",
            encoding="utf-8",
        ) as file:
            file.write(content)

        print("Generated:", args.output)
        print("Sources:", len(data["sources"]))
        print("Files:", len(data["files"]))

        return 0

    except (
        LicenseValidationError,
        OSError,
    ) as exc:
        print(
            f"Generation failed: {exc}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    sys.exit(main())
