# stankin-hackathon-2026
Инженерный кейс хакатона СТАНКИН 2026

[Карта ответственных поверхностей и контрольные размеры](docs/interface-map.md)

## Кейс Альфа-Банка — AI Process Architect

Модуль поиска узких мест и объяснения рекомендаций подготовил Максим Мещеряков. Первый сценарий использует правила и принимает JSON процесса после валидации. Пояснения DeepSeek доступны отдельным режимом с ключом из переменной окружения.

[Модуль](alpha-bank/recommendations) · [Контракт интеграции и запуск](alpha-bank/recommendations/recommendations_contract.md)

Для проверки из корня репозитория запустите команду в Python 3.10 или новее.

```sh
python -m unittest discover -s alpha-bank/recommendations -v
```
