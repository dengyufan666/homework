"""项目路径与常量配置。"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
RESULTS_DIR = DATA_DIR / "results"
DOCS_DIR = PROJECT_ROOT / "docs"
FIGURES_DIR = DOCS_DIR / "figures"

# 核心数据库文件与数据表名
DB_PATH = DATA_DIR / "requests_issues.db"
DB_TABLE = "issues"

REPO = "psf/requests"
API_BASE = "https://api.github.com"

for _d in (DATA_DIR, RAW_DIR, RESULTS_DIR, DOCS_DIR, FIGURES_DIR):
    _d.mkdir(parents=True, exist_ok=True)