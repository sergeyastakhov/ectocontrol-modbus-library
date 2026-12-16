# ectocontrol-modbus-packaging Specification

## Purpose

Упаковка библиотеки: имена дистрибутива и модуля, версия, зависимость, README для PyPI, публикация
из CI и проверки качества.

## Requirements

### Requirement: Дистрибутив и модуль названы по-разному

Пакет SHALL публиковаться на PyPI как `ectocontrol-modbus-library` и импортироваться как
`ectocontrol_modbus_library`; модуль MUST NOT совпадать с доменом интеграции `ectocontrol`.

#### Scenario: Установка и импорт

- **WHEN** выполняется `pip install ectocontrol-modbus-library`
- **THEN** доступен импорт `ectocontrol_modbus_library`, а модуля с именем `ectocontrol` пакет не
  предоставляет

### Requirement: Версия объявлена в одном месте

Версия SHALL быть объявлена в `pyproject.toml` и в `__version__` модуля, а тег релиза `vX.Y.Z` MUST
совпадать с обеими. Расхождение MUST ронять проверку до публикации.

#### Scenario: Тег не совпадает с версией

- **WHEN** тег `v0.2.0` поставлен при версии `0.1.0` в проекте
- **THEN** workflow публикации завершается ошибкой и пакет не отправляется

### Requirement: Нижняя граница зависимости подтверждена прогоном

Библиотека SHALL требовать `modbus-connection[tmodbus]>=4.12.4,<5`: tmodbus нужен для функций
адресации `0x46`/`0x47`, а нижняя граница взята из манифеста интеграции `modbus` в Home Assistant
2026.10.4. CI SHALL прогонять тесты на нижней границе и на последней версии 4.x.

#### Scenario: Тесты на нижней границе

- **WHEN** CI запускает матрицу зависимостей
- **THEN** один прогон ставит `modbus-connection==4.12.4`, другой — последнюю версию, и оба
  проходят с установленным tmodbus

### Requirement: CI проверяет формат, типы и покрытие

CI SHALL запускать `ruff format --check`, `ruff check`, `mypy --strict` по `src` и `pytest` с
покрытием не ниже 95 %. Тесты MUST идти на mock-бэкенде, без железа и Home Assistant.

#### Scenario: Снижение покрытия

- **WHEN** покрытие пакета опускается ниже 95 %
- **THEN** проверка падает

### Requirement: README годится для страницы PyPI

README SHALL содержать только абсолютные ссылки (`https://`, `mailto:` или якорь) и SHALL
объяснять устройство, установку и ограничения. Относительные ссылки MUST ронять проверку CI.

#### Scenario: Относительная ссылка

- **WHEN** в README добавлена ссылка на `docs/DEVICE-FACTS.md`
- **THEN** проверка ссылок падает и называет этот путь

### Requirement: Публикация идёт из CI по тегу

Публикация на PyPI SHALL выполняться workflow по тегу `vX.Y.Z` через trusted publishing. Версия и
тег SHALL проверяться до сборки; опубликованная версия и тег MUST NOT переписываться.

#### Scenario: Релиз из тега

- **WHEN** workflow запущен по тегу, совпадающему с версией проекта
- **THEN** пакет собирается, проходит проверки и публикуется через trusted publishing
