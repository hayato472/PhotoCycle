import hashlib
import json
import math
import time
from pathlib import Path

from skyfield.api import load, load_file
from skyfield.jpllib import SpiceKernel
from skyfield.timelib import Timescale

from src.model.astronomy import EphemerisInfo


class EphemerisRepository:
    """NASA JPL DE440sの読み込みと管理を行う。"""

    EXPECTED_DATASET = "DE440s"
    EXPECTED_SIZE = 32_726_016

    EXPECTED_MD5 = (
        "3917ee56769db332790c751e2168843d"
    )

    EXPECTED_SHA256 = (
        "c1c7feeab882263fc493a9d5a5b2ddd71"
        "b54826cdf65d8d17a76126b260a49f2"
    )

    EXPECTED_START_JD = 2396752.5
    EXPECTED_END_JD = 2506352.5
    EXPECTED_SEGMENT_COUNT = 14

    REQUIRED_BODIES = (
        "sun",
        "earth",
        "moon",
    )

    def __init__(
        self,
        ephemeris_path: Path,
        metadata_path: Path,
    ) -> None:

        self.ephemeris_path = Path(ephemeris_path)
        self.metadata_path = Path(metadata_path)

        self._ephemeris: SpiceKernel | None = None
        self._timescale: Timescale | None = None
        self._info: EphemerisInfo | None = None

    @property
    def is_loaded(self) -> bool:
        """天体暦が読み込まれているか確認する。"""

        return (
            self._ephemeris is not None
            and self._timescale is not None
            and self._info is not None
        )

    @property
    def ephemeris(self) -> SpiceKernel:

        if self._ephemeris is None:
            raise RuntimeError(
                "Ephemeris is not loaded."
            )

        return self._ephemeris

    @property
    def timescale(self) -> Timescale:

        if self._timescale is None:
            raise RuntimeError(
                "Timescale is not initialized."
            )

        return self._timescale

    @property
    def info(self) -> EphemerisInfo:

        if self._info is None:
            raise RuntimeError(
                "Ephemeris information is unavailable."
            )

        return self._info

    def _validate_files(self) -> None:
        """必要なファイルの存在とサイズを検証する。"""

        if not self.ephemeris_path.is_file():
            raise FileNotFoundError(
                f"Ephemeris not found: "
                f"{self.ephemeris_path}"
            )

        if not self.metadata_path.is_file():
            raise FileNotFoundError(
                f"Metadata not found: "
                f"{self.metadata_path}"
            )

        actual_size = self.ephemeris_path.stat().st_size

        if actual_size != self.EXPECTED_SIZE:
            raise ValueError(
                f"Invalid ephemeris size: "
                f"{actual_size}"
            )

    def _calculate_hashes(self) -> tuple[str, str]:
        """MD5とSHA-256を計算する。"""

        md5 = hashlib.md5(usedforsecurity=False)
        sha256 = hashlib.sha256()

        with self.ephemeris_path.open("rb") as file:

            while chunk := file.read(1024 * 1024):
                md5.update(chunk)
                sha256.update(chunk)

        return md5.hexdigest(), sha256.hexdigest()

    def _load_metadata(self) -> dict:
        """天体暦のメタデータを読み込み、検証する。"""

        with self.metadata_path.open(
            "r",
            encoding="utf-8",
        ) as file:

            metadata = json.load(file)

        if metadata["dataset"] != self.EXPECTED_DATASET:
            raise ValueError(
                "Unexpected ephemeris dataset."
            )

        verification = metadata["verification"]

        if verification["status"] != "success":
            raise ValueError(
                "Ephemeris verification was unsuccessful."
            )

        if verification["size_bytes"] != self.EXPECTED_SIZE:
            raise ValueError(
                "Metadata file size mismatch."
            )

        hashes = verification["hashes"]

        if hashes["md5"] != self.EXPECTED_MD5:
            raise ValueError(
                "Metadata MD5 mismatch."
            )

        if hashes["sha256"] != self.EXPECTED_SHA256:
            raise ValueError(
                "Metadata SHA-256 mismatch."
            )

        return metadata

    def load(self) -> EphemerisInfo:
        """天体暦を検証し、Skyfieldで読み込む。"""

        if self.is_loaded:
            return self.info

        started_at = time.perf_counter()

        self._validate_files()

        metadata = self._load_metadata()

        md5, sha256 = self._calculate_hashes()

        if md5 != self.EXPECTED_MD5:
            raise ValueError(
                "Ephemeris MD5 checksum mismatch."
            )

        if sha256 != self.EXPECTED_SHA256:
            raise ValueError(
                "Ephemeris SHA-256 checksum mismatch."
            )

        ephemeris = load_file(
            str(self.ephemeris_path)
        )

        try:

            timescale = load.timescale(
                builtin=True
            )

            for body in self.REQUIRED_BODIES:
                ephemeris[body]

            segments = ephemeris.spk.segments

            if len(segments) != self.EXPECTED_SEGMENT_COUNT:
                raise ValueError(
                    "Unexpected SPK segment count."
                )

            start_jd = max(
                segment.start_jd
                for segment in segments
            )

            end_jd = min(
                segment.end_jd
                for segment in segments
            )

            if not (
                math.isfinite(start_jd)
                and math.isfinite(end_jd)
                and start_jd < end_jd
            ):
                raise ValueError(
                    "Invalid ephemeris coverage."
                )

            if start_jd != self.EXPECTED_START_JD:
                raise ValueError(
                    "Unexpected coverage start."
                )

            if end_jd != self.EXPECTED_END_JD:
                raise ValueError(
                    "Unexpected coverage end."
                )

            verification = metadata["verification"]
            coverage = verification["coverage"]

            if coverage["time_scale"] != "TDB":
                raise ValueError(
                    "Unexpected ephemeris time scale."
                )

            if coverage["start_jd"] != start_jd:
                raise ValueError(
                    "Metadata coverage start mismatch."
                )

            if coverage["end_jd"] != end_jd:
                raise ValueError(
                    "Metadata coverage end mismatch."
                )

            if verification["segment_count"] != len(segments):
                raise ValueError(
                    "Metadata segment count mismatch."
                )

            info = EphemerisInfo(
                dataset=self.EXPECTED_DATASET,
                provider=metadata["provider"],
                size_bytes=self.EXPECTED_SIZE,
                md5=md5,
                sha256=sha256,
                start_jd=start_jd,
                end_jd=end_jd,
                time_scale="TDB",
                segment_count=len(segments),
            )

        except Exception:

            ephemeris.close()
            raise

        self._ephemeris = ephemeris
        self._timescale = timescale
        self._info = info

        elapsed = time.perf_counter() - started_at

        print(
            f"Ephemeris loaded: {info.dataset}"
        )

        print(
            f"SPK segments: {info.segment_count}"
        )

        print(
            f"Initialization time: {elapsed:.3f}s"
        )

        return info

    def close(self) -> None:
        """天体暦のリソースを解放する。"""

        try:

            if self._ephemeris is not None:
                self._ephemeris.close()

        finally:

            self._ephemeris = None
            self._timescale = None
            self._info = None