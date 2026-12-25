import csv
from datetime import datetime

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from config import ROOT_DIR


DATA_DIR = (
    ROOT_DIR
    / "data"
    / "visualization"
    / "astronomy"
)

SUN_PATH = DATA_DIR / "sun_positions.csv"
MOON_PATH = DATA_DIR / "moon_positions.csv"

OUTPUT_PATH = DATA_DIR / "celestial_preview.html"


def read_positions(path):
    with path.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        return list(csv.DictReader(file))


def main() -> None:
    sun = read_positions(SUN_PATH)
    moon = read_positions(MOON_PATH)

    figure = make_subplots(
        rows=2,
        cols=2,
        specs=[
            [{"type": "xy"}, {"type": "polar"}],
            [{"type": "xy"}, {"type": "xy"}],
        ],
        subplot_titles=[
            "Altitude over time",
            "Celestial sky path",
            "Azimuth over time",
            "Moon illumination",
        ],
    )

    for name, rows, color in [
        ("Sun", sun, "#f59e0b"),
        ("Moon", moon, "#64748b"),
    ]:
        times = [
            datetime.fromisoformat(
                row["datetime_jst"]
            ).strftime("%H:%M")
            for row in rows
        ]

        altitudes = [
            float(row["altitude_deg"])
            for row in rows
        ]

        azimuths = [
            float(row["azimuth_deg"])
            for row in rows
        ]

        figure.add_trace(
            go.Scatter(
                x=times,
                y=altitudes,
                name=name,
                line=dict(color=color),
                legendgroup=name,
            ),
            row=1,
            col=1,
        )

        figure.add_trace(
            go.Scatter(
                x=times,
                y=azimuths,
                name=name,
                line=dict(color=color),
                legendgroup=name,
                showlegend=False,
            ),
            row=2,
            col=1,
        )

        # 地平線以上の天体のみ描画
        visible = [
            i for i, altitude
            in enumerate(altitudes)
            if altitude >= 0
        ]

        figure.add_trace(
            go.Scatterpolar(
                r=[
                    90 - altitudes[i]
                    if i in visible else None
                    for i in range(len(rows))
                ],
                theta=azimuths,
                text=times,
                mode="lines+markers",
                name=name,
                line=dict(color=color),
                marker=dict(size=4),
                legendgroup=name,
                showlegend=False,
                connectgaps=False,
                hovertemplate=(
                    "%{text} JST"
                    "<br>Azimuth: %{theta:.2f} deg"
                    "<extra></extra>"
                ),
            ),
            row=1,
            col=2,
        )

    figure.add_trace(
        go.Scatter(
            x=[
                datetime.fromisoformat(
                    row["datetime_jst"]
                ).strftime("%H:%M")
                for row in moon
            ],
            y=[
                float(row["illumination_percent"])
                for row in moon
            ],
            name="Moon illumination",
            line=dict(color="#2563eb"),
        ),
        row=2,
        col=2,
    )

    figure.add_hline(
        y=0,
        line_dash="dash",
        line_color="#94a3b8",
        row=1,
        col=1,
    )

    figure.update_yaxes(
        title_text="Altitude (deg)",
        range=[-90, 90],
        row=1,
        col=1,
    )

    figure.update_yaxes(
        title_text="Azimuth (deg)",
        range=[0, 360],
        row=2,
        col=1,
    )

    figure.update_yaxes(
        title_text="Illumination (%)",
        range=[0, 100],
        row=2,
        col=2,
    )

    figure.update_xaxes(
        nticks=9,
        title_text="Time (JST)",
    )

    figure.update_layout(
        title=(
            "PhotoCycle - Sun and Moon Positions"
            "<br><sup>Yokohama / 2027-01-01 JST</sup>"
        ),
        template="plotly_white",
        height=850,
        polar=dict(
            radialaxis=dict(
                range=[0, 90],
                tickvals=[0, 30, 60, 90],
                ticktext=["90°", "60°", "30°", "0°"],
            ),
            angularaxis=dict(
                direction="clockwise",
                rotation=90,
                tickvals=[0, 90, 180, 270],
                ticktext=["N", "E", "S", "W"],
            ),
        ),
    )

    figure.write_html(
        str(OUTPUT_PATH),
        include_plotlyjs=True,
    )

    print(f"HTML saved: {OUTPUT_PATH}")
    print("Celestial visualization: SUCCESS")


if __name__ == "__main__":
    main()