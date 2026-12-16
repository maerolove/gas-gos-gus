# 10. Альтернативная сборка: GAS-узел в микроVM (vm-core, Virtax)

Идея: собрать альтернативную сборку GAS/GOS/GUS, где узел работает не в процессе/контейнере, а в **микроVM** (жёсткая изоляция + снапшоты + перенос).

## Почему

- Контейнер делит ядро с хостом; микроVM (KVM, свой VMM) даёт отдельное ядро и память.
- Снапшоты запущенной машины («points») позволяют клонировать готовый узел за доли секунды.
- Live migration — перенос узла между серверами без остановки.

## Кандидат платформы: Virtax (`boxd-sh/virtax`)

- Rust VMM на KVM + control/worker/ingress, OCI-образы, CoW-память и диски, eBPF-сети, `vx` CLI, SDK TypeScript/Rust.
- Лицензии: SDK/CLI/API — Apache-2.0; ядро — PolyForm Noncommercial 1.0.0 + small-company exception (бесплатно для физлиц/хомлабов/некоммерческих/компаний <25 чел. и <$10M revenue); kernel-модули и eBPF — GPL-2.0-only.
- Решение автора (16.12.2026): для альтернативной сборки лицензионные ограничения не блокер — можно использовать в любом варианте; при коммерческом использовании свериться с условиями.

## Шаги альтернативной сборки (концепт)

1. Собрать OCI-образ из репозитория `gas-gos-gus`: `python scripts/run.py --port 8110` + `gnu/` (образ на базе python:3.12-slim).
2. Поднять кластер Virtax (control + worker с KVM) — в тестовом окружении или локально на Linux.
3. `vx disk from-image <gas-image>` → `vx machine create <disk> --net ... -- python scripts/run.py --port 8110`.
4. `vx machine capture` → «point» (снапшот запущенного узла); новые узлы запускаются с него за ~0.1–0.3 с.
5. GAS-протокол поверх: `/nodes/register`, `/auth`, `/tasks/run`, `/surface/state`, `deed` — без изменений; `kind: vm-core` в манифесте.

## boot contract

Добавлен `kind: vm-core` (микроVM-рантайм) в таблицу рантаймов (`docs/01-architecture.md`): `asm-core | wasm-core | oci-core | vm-core | ns-core`.

## Ограничения

- Virtax требует Linux x86-64 с KVM; на Windows/без KVM не запускается.
- Для коммерческого использования за порогами лицензии нужна отдельная лицензия Virtax (или иной vm-core).
- В репозиторий не копируем код Virtax — только вызовы CLI/API.
