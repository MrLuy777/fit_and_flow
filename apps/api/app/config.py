import os
from dataclasses import dataclass
from pathlib import Path

# apps/api/app/config.py -> repoRoot is 3 levels up
REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    port: int
    host: str
    data_dir: Path
    db_path: Path
    web_dist_dir: Path

    @property
    def videos_dir(self) -> Path:
        return self.data_dir / "uploads" / "videos"

    @property
    def imports_dir(self) -> Path:
        return self.data_dir / "uploads" / "imports"

    @property
    def douyin_cookies_path(self) -> Path:
        env_path = os.getenv("DOUYIN_COOKIES_FILE")
        if env_path:
            return Path(env_path).resolve()
        return self.data_dir / "douyin_cookies.txt"

    @property
    def ai_config_path(self) -> Path:
        return self.data_dir / "ai_import_config.json"

    @property
    def asr_python_bin(self) -> str:
        import sys

        return os.getenv("ASR_PYTHON_BIN") or sys.executable

    @property
    def asr_model_name(self) -> str:
        return os.getenv("ASR_MODEL", "small")

    @property
    def asr_device(self) -> str:
        return os.getenv("ASR_DEVICE", "cuda")


def get_settings() -> Settings:
    port = int(os.getenv("PORT", "3000"))
    host = os.getenv("HOST", "0.0.0.0")
    data_dir = Path(os.getenv("DATA_DIR", str(REPO_ROOT / "data"))).resolve()
    db_path_env = os.getenv("DB_PATH")
    db_path = Path(db_path_env).resolve() if db_path_env else data_dir / "fit-and-flow.db"
    web_dist_dir = (REPO_ROOT / "apps" / "web" / "dist").resolve()

    return Settings(
        port=port,
        host=host,
        data_dir=data_dir,
        db_path=db_path,
        web_dist_dir=web_dist_dir,
    )
