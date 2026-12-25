
import hashlib
import json

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import src.repository.ephemeris_repository as repository_module

from src.config.settings import get_settings

from src.repository.ephemeris_repository import (
    EphemerisRepository,
)


# ==========================================
# Fixtures
# ==========================================

@pytest.fixture
def repository_fixture(tmp_path, monkeypatch):

    ephemeris_path = tmp_path / "de440s.bsp"
    metadata_path = tmp_path / "astronomy.json"

    # 実際のDE440sの代わりに小さな模擬データを使用
    content = b"PhotoCycle test ephemeris"

    ephemeris_path.write_bytes(content)

    md5 = hashlib.md5(
        content,
        usedforsecurity=False,
    ).hexdigest()

    sha256 = hashlib.sha256(
        content
    ).hexdigest()

    repository = EphemerisRepository(
        ephemeris_path=ephemeris_path,
        metadata_path=metadata_path,
    )

    # 模擬データに対応する検証値
    monkeypatch.setattr(
        repository,
        "EXPECTED_SIZE",
        len(content),
    )

    monkeypatch.setattr(
        repository,
        "EXPECTED_MD5",
        md5,
    )

    monkeypatch.setattr(
        repository,
        "EXPECTED_SHA256",
        sha256,
    )

    metadata = {
        "dataset": "DE440s",
        "provider": "NASA JPL / NAIF",
        "verification": {
            "status": "success",
            "size_bytes": len(content),
            "hashes": {
                "md5": md5,
                "sha256": sha256,
            },
            "segment_count": 14,
            "coverage": {
                "time_scale": "TDB",
                "start_jd": 2396752.5,
                "end_jd": 2506352.5,
            },
        },
    }

    metadata_path.write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )

    # SkyfieldのSPICE Kernelを模擬
    kernel = MagicMock()

    kernel.spk.segments = [
        SimpleNamespace(
            start_jd=2396752.5,
            end_jd=2506352.5,
        )
        for _ in range(14)
    ]

    timescale = MagicMock()

    load_file_mock = MagicMock(
        return_value=kernel
    )

    timescale_mock = MagicMock(
        return_value=timescale
    )

    monkeypatch.setattr(
        repository_module,
        "load_file",
        load_file_mock,
    )

    monkeypatch.setattr(
        repository_module.load,
        "timescale",
        timescale_mock,
    )

    fixture = SimpleNamespace(
        repository=repository,
        ephemeris_path=ephemeris_path,
        metadata_path=metadata_path,
        metadata=metadata,
        content=content,
        kernel=kernel,
        timescale=timescale,
        load_file_mock=load_file_mock,
        timescale_mock=timescale_mock,
    )

    try:

        yield fixture

    finally:

        repository.close()


def write_metadata(fixture):

    fixture.metadata_path.write_text(
        json.dumps(fixture.metadata),
        encoding="utf-8",
    )


# ==========================================
# Initial state
# ==========================================

def test_initial_state(repository_fixture):

    repository = repository_fixture.repository

    assert repository.is_loaded is False


@pytest.mark.parametrize(
    "property_name",
    [
        "ephemeris",
        "timescale",
        "info",
    ],
)
def test_property_before_loading(
    repository_fixture,
    property_name,
):

    repository = repository_fixture.repository

    with pytest.raises(RuntimeError):

        getattr(repository, property_name)


# ==========================================
# Successful loading
# ==========================================

def test_successful_load(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    info = repository.load()

    assert repository.is_loaded is True

    assert info.dataset == "DE440s"
    assert info.provider == "NASA JPL / NAIF"

    assert info.size_bytes == len(
        fixture.content
    )

    assert info.md5 == repository.EXPECTED_MD5

    assert (
        info.sha256
        == repository.EXPECTED_SHA256
    )

    assert info.segment_count == 14
    assert info.time_scale == "TDB"

    assert info.start_jd == 2396752.5
    assert info.end_jd == 2506352.5

    assert repository.ephemeris is fixture.kernel
    assert repository.timescale is fixture.timescale
    assert repository.info is info

    fixture.load_file_mock.assert_called_once_with(
        str(fixture.ephemeris_path)
    )

    fixture.timescale_mock.assert_called_once_with(
        builtin=True
    )

    for body in ("sun", "earth", "moon"):

        fixture.kernel.__getitem__.assert_any_call(
            body
        )


def test_repeated_load(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    first = repository.load()
    second = repository.load()

    assert first is second

    fixture.load_file_mock.assert_called_once()

    fixture.timescale_mock.assert_called_once()


# ==========================================
# File validation
# ==========================================

@pytest.mark.parametrize(
    "missing_file",
    ["ephemeris", "metadata"],
)
def test_missing_file(
    repository_fixture,
    missing_file,
):

    fixture = repository_fixture
    repository = fixture.repository

    if missing_file == "ephemeris":

        fixture.ephemeris_path.unlink()

    else:

        fixture.metadata_path.unlink()

    with pytest.raises(FileNotFoundError):

        repository.load()

    assert repository.is_loaded is False

    fixture.load_file_mock.assert_not_called()


def test_invalid_file_size(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    fixture.ephemeris_path.write_bytes(
        b"invalid"
    )

    with pytest.raises(
        ValueError,
        match="Invalid ephemeris size",
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.load_file_mock.assert_not_called()


# ==========================================
# Checksum validation
# ==========================================

def test_calculate_hashes(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    md5, sha256 = repository._calculate_hashes()

    assert md5 == repository.EXPECTED_MD5

    assert sha256 == repository.EXPECTED_SHA256


def test_invalid_md5(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    # サイズを維持したまま内容を変更
    fixture.ephemeris_path.write_bytes(
        b"x" * len(fixture.content)
    )

    with pytest.raises(
        ValueError,
        match="MD5 checksum mismatch",
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.load_file_mock.assert_not_called()


def test_invalid_sha256(
    repository_fixture,
    monkeypatch,
):

    fixture = repository_fixture
    repository = fixture.repository

    # MD5は一致するがSHA-256だけ異なる状態
    monkeypatch.setattr(
        repository,
        "_calculate_hashes",
        lambda: (
            repository.EXPECTED_MD5,
            "0" * 64,
        ),
    )

    with pytest.raises(
        ValueError,
        match="SHA-256 checksum mismatch",
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.load_file_mock.assert_not_called()


# ==========================================
# Metadata validation
# ==========================================

def test_invalid_metadata_json(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    fixture.metadata_path.write_text(
        "{invalid json",
        encoding="utf-8",
    )

    with pytest.raises(json.JSONDecodeError):

        repository.load()

    assert repository.is_loaded is False

    fixture.load_file_mock.assert_not_called()


@pytest.mark.parametrize(
    "path,value,message",
    [
        (
            ("dataset",),
            "DE999",
            "Unexpected ephemeris dataset",
        ),
        (
            ("verification", "status"),
            "failed",
            "verification was unsuccessful",
        ),
        (
            ("verification", "size_bytes"),
            -1,
            "Metadata file size mismatch",
        ),
        (
            ("verification", "hashes", "md5"),
            "0" * 32,
            "Metadata MD5 mismatch",
        ),
        (
            ("verification", "hashes", "sha256"),
            "0" * 64,
            "Metadata SHA-256 mismatch",
        ),
    ],
)
def test_invalid_metadata(
    repository_fixture,
    path,
    value,
    message,
):

    fixture = repository_fixture
    repository = fixture.repository

    target = fixture.metadata

    for key in path[:-1]:

        target = target[key]

    target[path[-1]] = value

    write_metadata(fixture)

    with pytest.raises(
        ValueError,
        match=message,
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.load_file_mock.assert_not_called()


# ==========================================
# Skyfield initialization
# ==========================================

def test_kernel_loading_failure(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    fixture.load_file_mock.side_effect = ValueError(
        "Invalid SPK file"
    )

    with pytest.raises(
        ValueError,
        match="Invalid SPK file",
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.timescale_mock.assert_not_called()


def test_timescale_failure(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    fixture.timescale_mock.side_effect = RuntimeError(
        "Timescale initialization failed"
    )

    with pytest.raises(
        RuntimeError,
        match="Timescale initialization failed",
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()


@pytest.mark.parametrize(
    "missing_body",
    ["sun", "earth", "moon"],
)
def test_missing_celestial_body(
    repository_fixture,
    missing_body,
):

    fixture = repository_fixture
    repository = fixture.repository

    def get_body(body):

        if body == missing_body:

            raise KeyError(body)

        return MagicMock()

    fixture.kernel.__getitem__.side_effect = get_body

    with pytest.raises(KeyError):

        repository.load()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()


# ==========================================
# SPK segment validation
# ==========================================

def test_invalid_segment_count(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    fixture.kernel.spk.segments.pop()

    with pytest.raises(
        ValueError,
        match="Unexpected SPK segment count",
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()


@pytest.mark.parametrize(
    "start_jd,end_jd,message",
    [
        (
            2506353.5,
            2506352.5,
            "Invalid ephemeris coverage",
        ),
        (
            2396753.5,
            2506352.5,
            "Unexpected coverage start",
        ),
        (
            2396752.5,
            2506351.5,
            "Unexpected coverage end",
        ),
        (
            float("inf"),
            2506352.5,
            "Invalid ephemeris coverage",
        ),
        (
            2396752.5,
            float("-inf"),
            "Invalid ephemeris coverage",
        ),
    ],
)
def test_invalid_segment_coverage(
    repository_fixture,
    start_jd,
    end_jd,
    message,
):

    fixture = repository_fixture
    repository = fixture.repository

    fixture.kernel.spk.segments = [
        SimpleNamespace(
            start_jd=start_jd,
            end_jd=end_jd,
        )
        for _ in range(14)
    ]

    with pytest.raises(
        ValueError,
        match=message,
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()


# ==========================================
# Metadata and SPK consistency
# ==========================================

@pytest.mark.parametrize(
    "path,value,message",
    [
        (
            ("coverage", "time_scale"),
            "UTC",
            "Unexpected ephemeris time scale",
        ),
        (
            ("coverage", "start_jd"),
            2396753.5,
            "Metadata coverage start mismatch",
        ),
        (
            ("coverage", "end_jd"),
            2506351.5,
            "Metadata coverage end mismatch",
        ),
        (
            ("segment_count",),
            13,
            "Metadata segment count mismatch",
        ),
    ],
)
def test_metadata_spk_mismatch(
    repository_fixture,
    path,
    value,
    message,
):

    fixture = repository_fixture
    repository = fixture.repository

    target = fixture.metadata["verification"]

    for key in path[:-1]:

        target = target[key]

    target[path[-1]] = value

    write_metadata(fixture)

    with pytest.raises(
        ValueError,
        match=message,
    ):

        repository.load()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()


# ==========================================
# Resource management
# ==========================================

def test_close_before_loading(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    repository.close()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_not_called()


def test_close_after_loading(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    repository.load()

    repository.close()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()

    for property_name in (
        "ephemeris",
        "timescale",
        "info",
    ):

        with pytest.raises(RuntimeError):

            getattr(repository, property_name)


def test_repeated_close(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    repository.load()

    repository.close()
    repository.close()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()


def test_reload_after_close(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    first_info = repository.load()

    repository.close()

    second_kernel = MagicMock()

    second_kernel.spk.segments = (
        fixture.kernel.spk.segments
    )

    fixture.load_file_mock.return_value = second_kernel

    second_info = repository.load()

    assert repository.is_loaded is True

    assert first_info is not second_info

    assert first_info == second_info

    assert repository.ephemeris is second_kernel

    assert fixture.load_file_mock.call_count == 2

    repository.close()

    fixture.kernel.close.assert_called_once()

    second_kernel.close.assert_called_once()


def test_close_failure_clears_state(repository_fixture):

    fixture = repository_fixture
    repository = fixture.repository

    repository.load()

    fixture.kernel.close.side_effect = RuntimeError(
        "Close failed"
    )

    with pytest.raises(
        RuntimeError,
        match="Close failed",
    ):

        repository.close()

    assert repository.is_loaded is False

    for property_name in (
        "ephemeris",
        "timescale",
        "info",
    ):

        with pytest.raises(RuntimeError):

            getattr(repository, property_name)


def test_retry_after_failed_initialization(
    repository_fixture,
):

    fixture = repository_fixture
    repository = fixture.repository

    fixture.timescale_mock.side_effect = RuntimeError(
        "Initialization failed"
    )

    with pytest.raises(RuntimeError):

        repository.load()

    assert repository.is_loaded is False

    fixture.kernel.close.assert_called_once()

    fixture.timescale_mock.side_effect = None

    second_kernel = MagicMock()

    second_kernel.spk.segments = (
        fixture.kernel.spk.segments
    )

    fixture.load_file_mock.return_value = second_kernel

    info = repository.load()

    assert repository.is_loaded is True

    assert info.dataset == "DE440s"

    assert repository.ephemeris is second_kernel


# ==========================================
# Real DE440s integration
# ==========================================

@pytest.mark.integration
def test_real_ephemeris_load_and_close():

    settings = get_settings()

    if not settings.ephemeris_path.is_file():

        pytest.skip("DE440s is unavailable")

    if not settings.astronomy_metadata_path.is_file():

        pytest.skip("Astronomy metadata is unavailable")

    repository = EphemerisRepository(
        ephemeris_path=settings.ephemeris_path,
        metadata_path=settings.astronomy_metadata_path,
    )

    try:

        info = repository.load()

        assert repository.is_loaded is True

        assert info.dataset == "DE440s"

        assert info.size_bytes == 32_726_016

        assert info.segment_count == 14

        assert info.md5 == repository.EXPECTED_MD5

        assert (
            info.sha256
            == repository.EXPECTED_SHA256
        )

        assert info.start_jd == 2396752.5
        assert info.end_jd == 2506352.5

        assert info.time_scale == "TDB"

        for body in ("sun", "earth", "moon"):

            assert repository.ephemeris[body] is not None

        assert repository.load() is info

    finally:

        repository.close()

    assert repository.is_loaded is False

    for property_name in (
        "ephemeris",
        "timescale",
        "info",
    ):

        with pytest.raises(RuntimeError):

            getattr(repository, property_name)
