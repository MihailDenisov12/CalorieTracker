from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppContext:
    """Неизменяемые данные текущего пользователя и путь к его БД."""

    user_id: int
    login: str
    db_path: Path
