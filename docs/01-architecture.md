# 01. Архитектура

## 1. Семь сущностей ядра

| # | Сущность | Что | Обязательные поля |
|---|---|---|---|
| 1 | **Идентичность** | ключ Ed25519, уровень A0–A4 | `pub`, `level`, `subject` |
| 2 | **Нода** | устройство | `node_id`, `manifest` (cpu/env/artifacts/display), `pub` |
| 3 | **Задача** | поручение на исполнение | `kind`, `payload`, `subject`, `auth_level`, `status` |
| 4 | **Артефакт** | контейнер/модуль/документ | `digest`, `size`, `license`, `author_sig` |
| 5 | **Поверхность** | как показать | `surface` (webapp/web/native/framebuffer/bits), `size_class` |
| 6 | **Приглашение** | как подключить | `code`, `level`, `expires_at`, одноразовое |
| 7 | **Bootstrap** | с чего начать с холодного старта | `spec_version`, `core`, `guarantees`, `links` |

Всё остальное (веса, STT, p2p, экономика) — надстройки, не ядро.

## 2. Инварианты ядра

1. **Ядро ≤ 1.5 МБ** — код классификатора + словарь + таблицы маршрутизации + веса Tier-0; RAM считается отдельно (цель ≤ 64 МБ).
2. **Всё подписано**: манифест, артефакт, задача (поручение), дело. Нет подписи — нет объекта.
3. **Офлайн — норма**: проверка подписи, digest, status list, снимка; сеть нужна только для синхронизации.
4. **Локальное не уезжает**: в сеть — хеши, манифесты, интенты, метрики; тексты — по поручению.
5. **Отказ детерминирован**: 401/403/404/409 + коды (`artifact_unsigned`, `license_denied`, `revoked`, `stale`).
6. **Одна суть — разные рендеры**: `/surface/{text,html,bits,json,state}`.
7. **Старт быстрый**: ≤ 250 мс тёплый, ≤ 1 с холодный; `boot_ms` пишется в лог.

## 3. Минимальный API (прототип)

```
POST /auth                         — токен A0–A4 (idp, subject, level, ttl)
POST /invites, POST /join          — приглашение и подключение ноды
POST /nodes/register, /nodes/heartbeat, GET /nodes
GET  /nodes/{id}/launch            — дескриптор «узел как программа»
POST /tasks, /tasks/claim, /tasks/result, /tasks/run, /tasks/plan, GET /tasks
POST /artifacts, GET /artifacts, GET /artifacts/{d}, GET /artifacts/{d}/blob
GET  /surface/{text,html,bits,json,state}
POST /status/publish, GET /status/current
GET  /bootstrap, GET /webapp, GET /metrics/nodes, POST /classify, /route
POST /modules, GET /modules, POST /weights/route
POST /tokens, GET /tokens          — реестр владения (цепочка prev_sig, подпись узла)
```

## 4. Boot contract

- `kind` ядра/рантайма: `asm-core | wasm-core | oci-core | ns-core`.
- ABI-минимум: `read`, `write`, `mmap`, `exit`; опционально `net`, `clock`, `entropy`. Нет возможности — ядро деградирует, а не падает.
- Самопроверка: ядро стартует, только если `digest` и `author_sig` совпали; иначе `artifact_unsigned`.
- Идентичность: ключ Ed25519 из RAM/файла/TPM; при отсутствии — гость A0, а не отказ.
- Состояние: append-only лог с цепочкой digest; нет диска — RAM + экспорт при первой возможности.
- Супервизор и backoff; `boot_ms` — часть протокола.

## 5. Узел как программа (дескриптор запуска)

```json
{"surface":"webapp|web|native|framebuffer|bits",
 "uri":"https://…/s/<node>",
 "auth":"required",
 "size_class":"bits|text|gui",
 "icon":"sha256:…",
 "title":"Моё рабочее место"}
```

`surface` — как открывать; `uri` — один ресурс для всех поверхностей; `auth` — нужен ли токен (A0 — нет); `size_class` — что реально умеет узел; `icon`, `title` — чтобы это выглядело программой, а не ссылкой.

| Среда | Как открывается | Хром |
|---|---|---|
| Telegram | WebApp-кнопка | нет |
| Windows | ярлык `.lnk` / PWA | нет адресной строки |
| Linux | `.desktop` | нет |
| macOS | `.app`-обёртка / WebApp | нет |
| Пейджер/1-bit | `/surface/bits` | нет |
| Киоск/тонкий клиент | framebuffer / `--kiosk` | нет |

## 6. Рантаймы юнита — «докеры там, где полезно»

| Класс узла | Рантайм (`kind`) | Почему |
|---|---|---|
| Серверы | **oci-core** (Docker/containers) | привычные образы, изоляция и лимиты; в прототипе уже есть `mode=container` |
| Личный ПК/ноутбук | **wasm-core** (WASI) | без привилегий, мгновенный старт, ядро 102 КБ |
| Голое железо / USB / GPU | **asm-core** (bare-metal UEFI ОС, llm.asm) | старт 74–94 мс без ОС |
| Многоагентная песочница | **ns-core** (namespace-изоляция, InferNode) / Ring-3 W^X | агент видит только разрешённые файлы; 15–30 МБ RAM |
| Страж на Linux | eBPF LSM-модуль (llm.asm `05-ebpf-jev`, 21 КБ) | 5.65 µs, 0 float; дешёвый «рефлекс» |

Общий контракт — `boot contract` (§4): `{kind, digest, author_sig, entry, size, boot_ms}`.
