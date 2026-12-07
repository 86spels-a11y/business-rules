# config_check.py — валидация profiles.yaml (9 осей), r18
import sys
from pathlib import Path
import yaml

VALID_AXES = ["бизнес", "метрика", "клиент", "время", "процесс",
              "деньги", "команда", "личное", "риск"]
SUM_EPS = 1e-6

def validate_profile(name, weights):
    if not isinstance(weights, dict):
        raise ValueError(f"Профиль {name!r}: не словарь, а {type(weights).__name__}")
    missing = [ax for ax in VALID_AXES if ax not in weights]
    if missing:
        raise ValueError(f"Профиль {name!r}: нет осей: {', '.join(missing)}")
    extra = [k for k in weights if k not in VALID_AXES]
    if extra:
        raise ValueError(f"Профиль {name!r}: неизвестные оси: {', '.join(extra)}")
    bad = [k for k, v in weights.items()
           if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 or v > 1]
    if bad:
        raise ValueError(f"Профиль {name!r}: некорректные веса: {', '.join(bad)}")
    total = sum(weights.values())
    if abs(total - 1.0) > SUM_EPS:
        raise ValueError(f"Профиль {name!r}: сумма {total:.3f}, должна быть 1.0")

def _validate_data(data):
    if not isinstance(data, dict):
        raise ValueError(f"Конфиг должен быть словарём, получено: {type(data).__name__} (пустой файл? комментарии без данных?)")
    for section in ("question_profiles", "keyword_overrides", "defaults"):
        if section not in data:
            raise ValueError(f"В YAML отсутствует секция {section!r}")
    for name, w in data["question_profiles"].items():
        validate_profile(f"question_profiles/{name}", w)
    for name, w in data["keyword_overrides"].items():
        validate_profile(f"keyword_overrides/{name}", w)
    validate_profile("defaults", data["defaults"])
    return data

def validate_config(path=Path("profiles.yaml")):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Не найден файл конфигурации: {path}")
    with path.open(encoding="utf-8") as f:
        return _validate_data(yaml.safe_load(f))

def main(argv):
    path = Path(argv[1]) if len(argv) > 1 else Path("profiles.yaml")
    try:
        validate_config(path)
    except Exception as e:
        print(f"INVALID: {e}", file=sys.stderr)
        return 1
    print("OK")
    return 0

if __name__ != "__main__":
    # контракт r17: pipeline.py делает import config_check —
    # битый конфиг убивает импорт до ключей и модели
    config = validate_config()

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
