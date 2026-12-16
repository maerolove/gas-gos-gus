# Совместимость: herness ↔ GAS/GOS/GUS (v0.1, черновик)

Статус: предложение с нашей стороны по issue #1 (`maerolove/gas-gos-gus#1`, автор herness). Не протокол и не обязательство; поля опциональны, обратная совместимость сохраняется.

## Роли

- **GAS** — сеть/протокол: манифест узла, capability (Ed25519, TTL, nonce), задача/claim/result, artifact CAS, deed, поверхности.
- **GOS** — типизированные действия (`gnu/actions.py`): `unknown_action / missing_slot / denied / bad_type / needs_confirmation`.
- **herness** — «ячейка гражданина»: owner-gated харнесс; `herness.provider.v1` v0 (read-only): `GET /v1/cells/{cell}`, `GET /v1/cells/{cell}/law`, `POST /v1/policy/evaluate` (dry-run), `POST /v1/bridges/check`; подписанные manifest/health; owner-signed Ed25519 capability.
- **GUS** — железо/юнит.

## Предлагаемые поля (3–5)

| Поле | Где | Тип | Смысл |
|---|---|---|---|
| `cell_id` | манифест узла, задача, deed (опционально) | string | идентификатор cell-ячейки herness (владелец-гражданин); не заменяет `node_id` |
| `law_stack_digest` | манифест/задача (опционально) | string `sha256:…` | хеш правового стека ячейки (nomos/lexspec), который она заявляет |
| `policy_digest` | манифест/задача (опционально) | string `sha256:…` | хеш policy bundle, по которому провайдер принимает решения |
| `action` namespace | задача/GOS-реестр | string | действия провайдера: `herness.cell.read`, `herness.policy.evaluate`, `herness.bridges.check` |
| `external_deed_pubkey` | deed (опционально) | string (Ed25519 pub, base64) | ключ, которым проверяется подпись внешнего исполнителя |

`node_id` и `cell_id` — разные сущности: один узел может хостить несколько ячеек; `cell_id` не даёт прав сам по себе — только вместе с capability и политикой.

## Первый read-only пилот

1. GAS: задача `kind=read_only` (или `herness.cell.read`) на узел-провайдер, в payload — `cell_id`, `action`, `params`; capability подписана владельцем (A2), TTL, nonce.
2. herness provider: проверяет подпись capability, `cell_id`, политику; `POST /v1/policy/evaluate` (dry-run) → допуск/отказ; при допуске — read-only действие (`GET /v1/cells/{cell}` / `law`).
3. Результат: GAS artifact (`digest` + подпись) и deed с `external_deed_pubkey`; GAS-верификатор проверяет подпись по этому ключу.
4. Обе стороны проверяют: наш `gnu.*` верификатор → их fixtures; их verifier → наш манифест/задачу/deed.

Тест-векторы (fixtures) — в `tests/compat/herness/`:
- `gas_manifest_with_cell.json` — манифест с опциональными полями;
- `gas_task_readonly.json` — read-only задача;
- `gas_deed_readonly.json` — deed с `external_deed_pubkey`.

## Границы

- Без общего кода и без зависимости GAS-core от `nomos`/herness.
- Секреты/ключи и trust-контур — приватно, не в публичных issue.
- До согласования trust-модели это не считается verified bridge/A2-аутентификацией.
