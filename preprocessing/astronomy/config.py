from pathlib import Path


# プロジェクトのルートディレクトリ
ROOT_DIR = Path(__file__).resolve().parents[2]

# データ保存先
RAW_DIR = ROOT_DIR / "data" / "raw" / "astronomy"
METADATA_DIR = ROOT_DIR / "data" / "metadata"

# 天体暦データの基本情報
DATASET_NAME = "DE440s"
DATA_PROVIDER = "NASA JPL / NAIF"

BASE_URL = (
    "https://naif.jpl.nasa.gov/pub/naif/"
    "generic_kernels/spk/planets/"
)

EPHEMERIS_FILENAME = "de440s.bsp"
EPHEMERIS_URL = BASE_URL + EPHEMERIS_FILENAME
CHECKSUM_URL = BASE_URL + "aa_checksums.txt"

# 公式配布ファイルの検証情報
EXPECTED_SIZE_BYTES = 32726016
EXPECTED_MD5 = "3917ee56769db332790c751e2168843d"

SOURCE_LAST_MODIFIED = "2020-12-21T19:39:26Z"

# ファイルパス
EPHEMERIS_PATH = RAW_DIR / EPHEMERIS_FILENAME
METADATA_PATH = METADATA_DIR / "astronomy.json"

# ダウンロード設定
CHUNK_SIZE = 1024 * 1024
DOWNLOAD_TIMEOUT = 120

# 必要な天体
REQUIRED_BODIES = {
    "sun": 10,
    "earth": 399,
    "moon": 301,
}


def create_output_directories() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)