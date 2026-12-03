"""Generate one SVG chart per ThemeFinder component for `gambling_1000`.

The input is the completed experiment's combined aggregated-results CSV.
"""

import argparse
import math
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

MODELS = (
    ("bedrock-gpt-6.2-astra-global_low", "6.2 Astra", "#2E6F95"),
    ("bedrock-gpt-6.2-sol-global_low", "6.2 Sol", "#5AA6D1"),
    ("bedrock-claude-opus-5-5-eu_low", "5.5 Opus", "#A34A28"),
    ("bedrock-claude-sonnet-5-5-eu_low", "5.5 Sonnet", "#D8844F"),
    ("gemini-4-argon-global_low", "4 Argon", "#5B8C5A"),
    ("gemini-4-neon-eu_low", "4 Neon", "#94C973"),
    ("gpt-4.1-sweden", "4.1", "#7057A3"),
    ("gpt-5.2-sweden_low", "5.2", "#8D76C8"),
    ("bedrock-claude-sonnet-5-eu_low", "5 Sonnet †", "#B96C4C"),
    ("bedrock-claude-haiku-5-5-eu_low", "5.5 Haiku ‡", "#E6A857"),
)
MODEL_ORDER = tuple(model for model, _, _ in MODELS)
CHART_LABELS = {model: label for model, label, _ in MODELS}
MODEL_COLORS = {model: color for model, _, color in MODELS}

# Quality data is retained in the input CSV but masked in these stages. The
# task output was incomplete after a validation failure, so the score is not
# comparable with complete output from the other models.
MASKED_QUALITY = {
    ("bedrock-claude-sonnet-5-eu_low", "mapping"),
    ("bedrock-claude-sonnet-5-eu_low", "generation"),
    ("bedrock-claude-sonnet-5-eu_low", "find_themes"),
    ("bedrock-claude-haiku-5-5-eu_low", "mapping"),
    ("bedrock-claude-haiku-5-5-eu_low", "find_themes"),
}

MAPPING_QUALITY_METRICS = ("f1_score_mean", "accuracy_score_mean", "overlap_rate_mean")
THEME_QUALITY_METRICS = (
    "f1_score_mean",
    "groundedness_mean",
    "information_retention_mean",
    "clarity_mean",
    "specificity_mean",
    "redundancy_mean",
)
REFINEMENT_QUALITY_METRICS = (
    "clarity_mean",
    "specificity_mean",
    "information_equivalence_mean",
)
OPERATING_METRICS = ("cost_usd", "latency_seconds", "total_tokens")
RELIABILITY_METRICS = ("output_consistency_f1", "validation_errors", "total_warnings")

STAGES = {
    "mapping": (
        "Mapping",
        MAPPING_QUALITY_METRICS + OPERATING_METRICS + RELIABILITY_METRICS,
    ),
    "generation": (
        "Generation",
        THEME_QUALITY_METRICS + OPERATING_METRICS + RELIABILITY_METRICS,
    ),
    "find_themes": (
        "Finding themes",
        THEME_QUALITY_METRICS + OPERATING_METRICS + RELIABILITY_METRICS,
    ),
    "condensation": (
        "Condensation",
        THEME_QUALITY_METRICS + OPERATING_METRICS + RELIABILITY_METRICS,
    ),
    "refinement": (
        "Refinement",
        REFINEMENT_QUALITY_METRICS + OPERATING_METRICS + RELIABILITY_METRICS,
    ),
}

METRIC_LABELS = {
    "f1_score_mean": "F1",
    "accuracy_score_mean": "Exact-match\naccuracy",
    "overlap_rate_mean": "Overlap",
    "groundedness_mean": "Groundedness",
    "information_retention_mean": "Information\nretention",
    "clarity_mean": "Clarity",
    "specificity_mean": "Specificity",
    "redundancy_mean": "Redundancy\n(lower is better)",
    "information_equivalence_mean": "Information\nequivalence",
    "output_consistency_f1": "Repeat\nconsistency F1",
    "validation_errors": "Validation\nevents",
    "total_warnings": "Warnings",
    "cost_usd": "Task cost /\nrepeat (USD)",
    "latency_seconds": "Gateway latency /\nrepeat (min)",
    "total_tokens": "Task tokens /\nrepeat (millions)",
}
QUALITY_METRICS = frozenset(
    MAPPING_QUALITY_METRICS
    + THEME_QUALITY_METRICS
    + REFINEMENT_QUALITY_METRICS
    + ("output_consistency_f1",)
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, required=True, help="Combined aggregated-results CSV."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory in which to write the component SVG charts.",
    )
    return parser.parse_args()


def load_results(path: Path) -> pd.DataFrame:
    """Load the completed ten-model, five-component experiment results."""
    data = pd.read_csv(path)
    required_columns = {"model_tag", "eval", *METRIC_LABELS}
    missing_columns = required_columns - set(data.columns)
    if missing_columns:
        raise ValueError(
            f"Result CSV is missing required columns: {', '.join(sorted(missing_columns))}"
        )

    expected_pairs = {(model, stage) for model in MODEL_ORDER for stage in STAGES}
    observed_pairs = set(zip(data["model_tag"], data["eval"], strict=True))
    if observed_pairs != expected_pairs or data.duplicated(["model_tag", "eval"]).any():
        raise ValueError(
            "Result CSV must contain exactly one row for every model/component pair"
        )

    data["model_tag"] = pd.Categorical(data["model_tag"], MODEL_ORDER, ordered=True)
    return data.sort_values(["eval", "model_tag"], kind="stable").reset_index(drop=True)


def display_value(metric: str, value: float) -> float:
    if metric == "latency_seconds":
        return value / 60
    if metric == "total_tokens":
        return value / 1_000_000
    return value


def metric_values(
    data: pd.DataFrame, stage: str, metric: str
) -> tuple[list[float], list[bool]]:
    stage_rows = data[data["eval"] == stage].set_index("model_tag")
    values: list[float] = []
    masked: list[bool] = []
    for model in MODEL_ORDER:
        value = stage_rows.at[model, metric]
        hidden = (
            (model, stage) in MASKED_QUALITY and metric in QUALITY_METRICS
        ) or pd.isna(value)
        values.append(0.0 if hidden else display_value(metric, float(value)))
        masked.append(hidden)
    return values, masked


def plot_metric(axis: plt.Axes, data: pd.DataFrame, stage: str, metric: str) -> None:
    values, masked = metric_values(data, stage, metric)
    bars = axis.bar(
        range(len(MODEL_ORDER)),
        values,
        color=[MODEL_COLORS[model] for model in MODEL_ORDER],
        edgecolor="#23323f",
        linewidth=0.35,
    )

    if metric in QUALITY_METRICS and metric != "redundancy_mean":
        axis.set_ylim(0, 1.06)
    elif metric == "redundancy_mean":
        visible_values = [
            value for value, hidden in zip(values, masked, strict=True) if not hidden
        ]
        axis.set_ylim(0, max(0.02, max(visible_values or [0.01]) * 1.25))
    elif metric in {"validation_errors", "total_warnings"}:
        axis.set_ylim(0, max(values or [1]) * 1.2 + 1)
    else:
        axis.set_ylim(0, max(values or [1]) * 1.18)

    for index, (bar, hidden) in enumerate(zip(bars, masked, strict=True)):
        if hidden:
            bar.set_height(0)
            bar.set_facecolor("#E5E7EB")
            bar.set_edgecolor("#9CA3AF")
            bar.set_hatch("//")
            axis.text(
                index,
                axis.get_ylim()[1] * 0.43,
                "N/A\nvalidation",
                ha="center",
                va="center",
                fontsize=7,
                color="#4B5563",
                rotation=90,
            )

    axis.set_title(METRIC_LABELS[metric], fontsize=10, weight="bold", pad=9)
    axis.set_xticks(
        range(len(MODEL_ORDER)),
        [CHART_LABELS[model] for model in MODEL_ORDER],
        fontsize=7,
    )
    axis.tick_params(axis="x", length=0, pad=3, labelrotation=35)
    for tick in axis.get_xticklabels():
        tick.set_ha("right")
    axis.tick_params(axis="y", labelsize=8)
    axis.grid(axis="y", color="#D1D5DB", linewidth=0.6, alpha=0.75)
    axis.set_axisbelow(True)
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color("#9CA3AF")


def save_stage_chart(data: pd.DataFrame, stage: str, output_dir: Path) -> None:
    """Save one component's quality, operating and reliability metrics as SVG."""
    title, metrics = STAGES[stage]
    columns = 3
    figure, axes = plt.subplots(
        math.ceil(len(metrics) / columns),
        columns,
        figsize=(15, 5.4 * math.ceil(len(metrics) / columns)),
        layout="constrained",
    )
    axes_list = list(axes.flat)
    for axis, metric in zip(axes_list, metrics, strict=True):
        plot_metric(axis, data, stage, metric)
    for axis in axes_list[len(metrics) :]:
        axis.axis("off")
    figure.suptitle(
        f"{title} — functional, operating and reliability evidence",
        fontsize=17,
        weight="bold",
    )
    figure.savefig(
        output_dir / f"stage_{stage}_bar_charts.svg",
        bbox_inches="tight",
        facecolor="white",
    )
    plt.close(figure)


def main() -> None:
    args = parse_args()
    data = load_results(args.input)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for stage in STAGES:
        save_stage_chart(data, stage, args.output_dir)
    print(f"Wrote {len(STAGES)} SVG charts to {args.output_dir}")


if __name__ == "__main__":
    main()
