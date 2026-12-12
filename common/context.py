from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppContext:
    user_id: int
    login: str
    db_path: Path
