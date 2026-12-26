from pathlib import Path

import geopandas as gpd
import plotly.express as px


ROOT_DIR = Path(__file__).resolve().parents[2]

INPUT_PATH = (
    ROOT_DIR
    / "data/processed/candidates"
    / "shooting_candidates.parquet"
)

OUTPUT_DIR = (
    ROOT_DIR
    / "data/visualization/candidates"
)

OUTPUT_PATH = (
    OUTPUT_DIR
    / "shooting_candidates.html"
)


def main():

    gdf = gpd.read_parquet(INPUT_PATH)

    df = gdf.drop(
        columns="geometry"
    ).copy()

    df["display_name"] = df["name"].fillna(
        "Unnamed candidate"
    )

    fig = px.scatter_map(
        df,
        lat="latitude",
        lon="longitude",
        color="category",
        hover_name="display_name",
        hover_data=[
            "candidate_id",
            "ground_elevation_m",
            "orthometric_height_m",
            "dem_source",
        ],
        zoom=13,
        center={
            "lat": 35.455,
            "lon": 139.635,
        },
        map_style="open-street-map",
        title="PhotoCycle - Shooting Candidates",
        height=850,
    )

    fig.update_traces(
        marker={"size": 6, "opacity": 0.75}
    )

    fig.update_layout(
        margin={
            "l": 0,
            "r": 0,
            "t": 45,
            "b": 0,
        }
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig.write_html(
        OUTPUT_PATH,
        include_plotlyjs=True,
    )

    negative = df[
        df["ground_elevation_m"] < 0
    ]

    print("Total candidates:", len(df))
    print("Negative elevations:", len(negative))

    print(
        negative[[
            "candidate_id",
            "display_name",
            "latitude",
            "longitude",
            "ground_elevation_m",
        ]].sort_values(
            "ground_elevation_m"
        ).head(20).to_string(index=False)
    )

    print("Output:", OUTPUT_PATH)
    print("PASS: Candidate visualization generated")


if __name__ == "__main__":
    main()
