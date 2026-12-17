# GAS / GOS / GUS · архив первого описания

> Исторический текст. Команды, числа и утверждения о готовности ниже устарели. Актуальные [запуск](README.md#quick-start) и [статус](docs/02-status-roadmap.md). Выдача токенов в обычном профиле отключена.

**GAS — GNU Adaptive System** — открытая инфраструктура узлов: как устройство описывает себя, получает право на действие, исполняет поручение и оставляет проверяемый след. Это не операционная система и не приложение — это протокол и связанные с ним слои.

> **Одной фразой:** нажимаешь кнопку на своём устройстве и получаешь доступ к личному рабочему пространству и подключённым вычислительным ресурсам; компактные ИИ-модули помогают ими управлять.

## Три части

| Часть | Что это | Чего это НЕ |
|---|---|---|
| **GAS** | GNU Adaptive System — протокол сети: манифест узла, capability (U→O→A→S), поручение и «дело» (deed), status list | не ОС, не сервер |
| **GOS** | базовая ИИ-система: минимальный классификатор + рантайм + подключаемые модули/веса (языки, память, инструменты, интерфейс) | не браузер, не панель |

**GUS-юнит (физически):** **открытый мульти-сокет переходник** в райзер/слот PCIe (или USB4) с управляющим чипом и постоянной памятью (флеш/накопитель), из которой загружается инференс и инициализируется карта; накопитель расширяется вверх/вниз. **Чип — любой доступный, способный поддержать нужный функционал**; сборка юнита — максимально **без пайки** (слоты, разъёмы, готовые модули). **GAS** связывает такие юниты, **GOS** даёт им ИИ-ядро. Контракт юнита и варианты реализации — в [docs/01-architecture.md](docs/01-architecture.md).
| **GUS** | **юнит**: обвязка узла — переходник/райзер с управляющим чипом и постоянной памятью, из которого поднимается инференс и подключается карта (GPU); накопитель расширяется вверх и вниз любой картой. У юнита есть **контракт юнита** (манифест совместимости); конкретная ОС/рантайм — **профиль GUS** | не просто «папка с манифестом»; но и не «товар с полки» — контракт и профили открыты |

## Базовые основы

- **Личное — локально.** В сеть уходят хеши, манифесты, интенты, метрики; тексты — только по поручению.
- **Всё подписано.** Манифест, артефакт, задача, дело. Нет подписи — нет объекта.
- **Офлайн — норма.** Проверка подписи, digest, status list работает без сети; сеть нужна только для синхронизации.
- **Ядро ≤ 1.5 МБ.** Классификатор + маршрутизация + таблицы. Всё остальное — сменные модули; интерпретатор и библиотеки в ядро не входят.
- **Одна суть — разные рендеры.** Одно состояние — `/surface/{text,html,bits,json,state}`.
- **Узел как программа.** `display` + `launch`: узел сам говорит, как его открыть — WebApp в Telegram, окно на ПК, символы на пейджере; без браузера и «хрома».
- **Отказ детерминирован.** 401/403/404/409 и коды причин (`artifact_unsigned`, `license_denied`, `revoked`, `stale`).
- **Старт быстрый.** ≤ 250 мс тёплый, ≤ 1 с холодный; `boot_ms` пишется в лог как часть протокола.

## Архитектура (слои)

```
L5  GAS-сеть        манифест · capability A0–A4 · поручение · deed · приглашения · владение
L4  GOS-ядро ИИ     интент → типизированное действие → песочница → deed; сменные веса
L3  Рантаймы юнита  kind: wasm-core | asm-core | oci-core | ns-core
L2  Изоляция        OCI/Docker (серверы) · Ring-3 W^X (bare-metal ОС) · 9P-namespace · eBPF-страж · WASI
L1  Железо/ОС       Windows/Linux · bare-metal UEFI (USB) · ARM64/RISC-V
```

Общий контракт запуска для любого рантайма: `{kind, digest, author_sig, entry, size, boot_ms}`.

## Что уже есть

- **Прототип протокола** (Python/FastAPI): `/auth` (A0–A4), `/nodes/*`, `/tasks/*` (поручение, claim, result, run, plan), `/artifacts` (CAS + подпись), `/invites` + `/join`, `/surface/*`, `/nodes/{id}/launch`, `/status/current`, `/tokens` (реестр владения), `/weights/route`, `/classify`; CLI и старт узла одной командой; 117 тестов.
- **Ядро Tier-0 (Rust → WebAssembly):** `core.wasm` 102 КБ (`wasm32-wasip1`), тот же алгоритм, что в Python: n-граммы + CRC32 + softmax-SGD; 6/6 фраз совпадают.
- **Telegram-бот:** вход через `/auth` по `tg:<chat_id>`, регистрация ноды `node:tg-<id>`, `/start /auth /whoami /stand`, кнопка WebApp-рабочего места.
- **Рефлексная ОС юнита:** найдена и разобрана (llm.asm, MIT): bare-metal UEFI 50–116 КБ, старт 74–94 мс, 0 предустановленных приложений — модель сама пишет приложения в песочницу Ring-3.
- **Кандидаты в ИИ-ядро GOS:** llm-os (Apache-2.0), AIOS, infernode, herness и др. — см. [docs/03-projects.md](docs/03-projects.md).
- **Сеть L5:** опорный образец — dpc-messenger (P2P, 6-tier fallback, knowledge commits, privacy firewall).

## Быстрый старт (прототип)

Требования: Python 3.10+ (проверено на 3.14) и `pip`.

```bash
git clone https://github.com/maerolove/gas-gos-gus.git
cd gas-gos-gus
pip install -r requirements.txt

# 1) самопроверка протокола — 117 тестов
python -m pytest -q

# 2) демо: манифест, классификация интента, задача, поверхности
python demo.py

# 3) API-сервер узла (Swagger: http://127.0.0.1:8110/docs)
python scripts/run.py --port 8110

# или в Docker (OCI-образ):
docker build -t gas-gos-gus . && docker run --rm -p 8110:8110 gas-gos-gus
```

Что потрогать в API: `GET /health`, `GET /manifest`, `POST /classify`, `POST /auth`, `POST /tasks`, `GET /surface/{text,html,bits,json,state}`, `GET /nodes`, `POST /artifacts`, `GET /bootstrap`, `GET /metrics/nodes`.

Опционально:
- **Ядро Tier-0 на Rust → WebAssembly:** `cd core-rs && cargo build --release --target wasm32-wasip1`; прогон без сборки — `node core-rs/run_wasi.js "контейнер не стартует после деплоя"` (готовый `core-rs/core.wasm` 102 КБ уже в репозитории).
- **Telegram-бот:** задать `GAS_BOT_TOKEN` и `GAS_API` в окружении или `.env`, затем `python bot/run_local.py` (команды `/start /auth /whoami /stand`).
- **Подключить узел:** `python start_node.py --server http://127.0.0.1:8110 --code <invite>`; приглашение выдаёт `POST /invites`.

Структура:

```
gnu/            протокол: manifest, capability, deed, keys, auth, nodes, artifacts, surface, classifier, router, modules, weights, invites, ownership
business/       FastAPI-приложение и адаптеры (app.py, engines, webapp, summary, docs_gen)
cli/            gasctl.py — CLI узла (login, invite, join, classify, task, tasks, state, watch, plan, artifacts, run)
bot/            Telegram-бот (long polling, без зависимостей)
core-rs/        ядро Tier-0 на Rust (wasm32-wasip1, 102 КБ) + run_wasi.js
scripts/run.py  запуск API (uvicorn)
demo.py         сквозное демо на TestClient
start_node.py   подключение узла по приглашению
docs/           термины, архитектура, статус, каталог проектов, безопасность, идеи
```

## Документы

- [docs/00-terms.md](docs/00-terms.md) — термины: GAS, GOS, GUS, уровни A0–A4, слои
- [docs/01-architecture.md](docs/01-architecture.md) — 7 сущностей, инварианты, API, boot contract, рантаймы
- [docs/02-status-roadmap.md](docs/02-status-roadmap.md) — статус и роадмап
- [docs/03-projects.md](docs/03-projects.md) — каталог проектов по GAS/GOS/GUS
- [docs/04-security.md](docs/04-security.md) — модель безопасности и границы
- [docs/05-ideas.md](docs/05-ideas.md) — поверхности, нейрорендер, 64k, рефлексная ОС
- [docs/06-agents-multiplex.md](docs/06-agents-multiplex.md) — мультиплексирование агентов (частотное разделение), эфемерные агенты, холодный старт
- [docs/07-gos-core.md](docs/07-gos-core.md) — спека GOS-core v0.1: интент → действие → песочница → deed, реестр модулей, приёмочные тесты
- [docs/08-github-free-training.md](docs/08-github-free-training.md)
- [docs/09-status-2026-12-16.md](docs/09-status-2026-12-16.md) — что происходит и насколько готово (статус на 16.12.2026)
- [docs/10-alt-virtax.md](docs/10-alt-virtax.md) — альтернативная сборка: GAS-узел в микроVM (vm-core, Virtax) — бесплатные ресурсы GitHub для коротких экспериментов (Actions / Codespaces)

## Лицензии

- Код: **Apache-2.0** (см. [LICENSE](LICENSE)).
- Тексты и спецификации: **CC BY 4.0** (см. [NOTICE](NOTICE)).
- Проекты в каталоге [docs/03-projects.md](docs/03-projects.md) — со своими лицензиями; здесь только ссылки и обзоры, без копирования кода.

## Чего этот проект не заявляет

- Не «новая ОС» и не «замена Windows/Linux».
- Не «ОС в 1 МБ с ИИ».
- Не «аттестация/аудит/техзащита» — протокол лишь оставляет проверяемый след.
- Не «без драйверов», не «без центра», не «trustless».
- Не «заработок на старых устройствах».
- Аппаратные профили (картриджи, NPU-флешки) — отдельные изделия, не часть этого протокола.

## Участие и безопасность

- Уязвимости и утечки — только приватно, без публикации секретов; см. [SECURITY.md](SECURITY.md).
- В репозиторий не попадают секреты, IP-адреса узлов, пути с именами пользователей и личные данные.
