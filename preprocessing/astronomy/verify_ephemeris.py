import hashlib
import json
import time
from pathlib import Path

import numpy as np
from skyfield.api import load, load_file

from config import (
    CHUNK_SIZE,
    EPHEMERIS_PATH,
    EXPECTED_MD5,
    EXPECTED_SIZE_BYTES,
    REQUIRED_BODIES,
)


def calculate_hashes(path: Path) -> dict:
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()

    with path.open("rb") as file:
        while chunk := file.read(CHUNK_SIZE):
            md5.update(chunk)
            sha256.update(chunk)

    return {
        "md5": md5.hexdigest(),
        "sha256": sha256.hexdigest(),
    }


def verify_ephemeris(path: Path) -> dict:
    start_time = time.perf_counter()

    if not path.is_file():
        raise FileNotFoundError(path)

    # 1. ファイル容量の検証
    size_bytes = path.stat().st_size

    if size_bytes != EXPECTED_SIZE_BYTES:
        raise ValueError(
            f"Invalid file size: {size_bytes} bytes"
        )

    print("File size: OK")

    # 2. チェックサムの検証
    hashes = calculate_hashes(path)

    if hashes["md5"] != EXPECTED_MD5:
        raise ValueError(
            f"MD5 mismatch: {hashes['md5']}"
        )

    print("MD5 checksum: OK")
    print(f"SHA-256: {hashes['sha256']}")

    # 3. SPKファイルヘッダーの検証
    with path.open("rb") as file:
        header = file.read(8)

    if header != b"DAF/SPK ":
        raise ValueError(
            f"Invalid SPK header: {header!r}"
        )

    print("SPK header: OK")

    # 4. Skyfieldによる読み込み
    ephemeris = load_file(str(path))

    try:
        timescale = load.timescale(builtin=True)

        # 5. 必要な天体の存在確認
        available_bodies = {}

        for name, body_id in REQUIRED_BODIES.items():
            body = ephemeris[body_id]

            available_bodies[name] = {
                "naif_id": body_id,
                "available": True,
            }

            print(f"Body {name}: OK")

        # 6. セグメント情報の取得
        segments = []

        for segment in ephemeris.segments:
            spk_segment = segment.spk_segment

            segments.append({
                "center": int(segment.center),
                "target": int(segment.target),
                "start_jd": float(spk_segment.start_jd),
                "end_jd": float(spk_segment.end_jd),
            })

        if not segments:
            raise ValueError("No SPK segments found")

        # 全セグメントに共通する保守的な有効期間
        start_jd = max(
            segment["start_jd"]
            for segment in segments
        )

        end_jd = min(
            segment["end_jd"]
            for segment in segments
        )

        if start_jd >= end_jd:
            raise ValueError("Invalid coverage period")

        start_date = timescale.tdb_jd(
            start_jd
        ).tdb_calendar()

        end_date = timescale.tdb_jd(
            end_jd
        ).tdb_calendar()

        # 7. 実際の天体位置計算
        test_time = timescale.utc(
            2027, 1, 1, 0, 0, 0
        )

        earth = ephemeris["earth"]

        for name in ("sun", "moon"):
            position = (
                earth.at(test_time)
                .observe(ephemeris[name])
                .apparent()
            )

            if not np.all(
                np.isfinite(position.position.km)
            ):
                raise ValueError(
                    f"Invalid position: {name}"
                )

            distance_km = float(
                position.distance().km
            )

            if distance_km <= 0:
                raise ValueError(
                    f"Invalid distance: {name}"
                )

            print(
                f"Position calculation {name}: OK "
                f"({distance_km:,.2f} km)"
            )

        report = {
            "status": "success",
            "filename": EPHEMERIS_PATH.name,
            "size_bytes": size_bytes,
            "hashes": hashes,
            "format": "SPICE SPK",
            "bodies": available_bodies,
            "segment_count": len(segments),
            "segments": segments,
            "coverage": {
                "time_scale": "TDB",
                "start_jd": start_jd,
                "end_jd": end_jd,
                "start_calendar": [
                    float(value)
                    for value in start_date
                ],
                "end_calendar": [
                    float(value)
                    for value in end_date
                ],
            },
        }

    finally:
        ephemeris.close()

    elapsed = time.perf_counter() - start_time

    print(f"Verification completed: {elapsed:.3f} s")

    return report


def main() -> None:
    report = verify_ephemeris(EPHEMERIS_PATH)

    print(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()