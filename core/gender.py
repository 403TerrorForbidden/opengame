from typing import Any


def is_female(char: Any) -> bool:
    """Определяет женский род по полям модели персонажа."""
    if getattr(char, "is_female", False):
        return True
    gender = str(getattr(char, "gender", getattr(char, "sex", ""))).lower().strip()
    return gender in {"f", "female", "ж", "жен", "woman"}


def gender_form(char: Any, male: str, female: str) -> str:
    """Возвращает нужную словоформу для персонажа."""
    return female if is_female(char) else male


def g(char: Any, male: str, female: str) -> str:
    """Короткий алиас для существующих вызовов."""
    return gender_form(char, male, female)
