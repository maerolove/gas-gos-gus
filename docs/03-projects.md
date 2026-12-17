# 03. Каталог проектов по GAS / GOS / GUS

Обзор существующих открытых проектов, которые ложатся на слои GAS/GOS/GUS. Данные — из публичных README и GitHub API (снимок 16.12.2026); звёзды и лицензии проверяйте перед использованием. Здесь только ссылки и обзоры — код не копируется.

## GAS — сеть (L5)

### [mikhashev/dpc-messenger](https://github.com/mikhashev/dpc-messenger) — D-PC Messenger
Децентрализованный P2P-мессенджер для совместной работы людей и ИИ-агентов: сообщения идут напрямую, без сервера; опциональный Hub — только discovery, OAuth и WebRTC-сигналинг.

- **Лицензии:** клиент — GPL v3, `dpc-protocol` — LGPL v3, Hub — AGPL v3, спецификации — **CC0 1.0**.
- **Что даёт L5:** DPTP v1.21 — фрейминг «10-байтный ASCII-заголовок длины + UTF-8 JSON», лимит 64 МиБ (64 КиБ до `HELLO`), транспорт-агностик; идентичность `dpc-node-…` из SHA-256 ключа; 6-ступенчатый fallback: IPv6 → IPv4 TLS → WebRTC → UDP hole punch → relay → gossip; **knowledge commits** (canonical JSON + hash + подпись + голосование); **privacy firewall** (правила как данные, field-level); **remote inference** (узел отдаёт свой GPU/модель соседу); агент с памятью и Telegram-мост.
- **Стек:** Python, Tauri 2 + SvelteKit 5; версия 0.31.1 Alpha; ветки `main` (релизы) и `dev` (разработка).

## GUS — юнит, рефлексная ОС (L1–L3)

### [alesha-pro/llm.asm](https://github.com/alesha-pro/llm.asm) — bare-metal ИИ без ОС
UEFI Ring-0 загрузчик и инференс на «голом железе»: без Linux, CUDA, `nvidia.ko`, libc. Автор — Алексей Фатеев; канал автора в Telegram: [@fuckup_files](https://t.me/fuckup_files), блог `alesha.pro`.

- **Лицензия:** MIT. ~8 500★ (снимок 16.12.2026).
- **Модули:**
  - `00-engine` — UEFI Ring-0 + SASS-ядра (GPU, RTX 30xx);
  - `01-qwen3-inference` — CPU-инференс Qwen3-0.6B, `main.asm` ~35 КБ (бинарь 33 КБ);
  - `02-baremetal-os` — SMP-ОС без ОС: 50 КБ, холодный старт 74–94 мс;
  - `03-minigpt-train` — тренер Mini-GPT, ~34 КБ;
  - `04-ring1-kernel-surgeon` — hypervisor AMD SVM;
  - `05-ebpf-jev` — INT8-RNN в eBPF LSM, 21 КБ, ~5.65 µs, 0 float;
  - `06-zero-app-os` — «нулевая ОС»: 0 предустановленных приложений, модель пишет x86-64 приложения в Ring-3 `W^X/NX`-песочницу, Ring-0 self-healing;
  - `shared/` — math, matmul, transformer, tokenizer, threads, usb2ps2, syscalls (12 323 строки / 14 NASM).
- **Что даёт GAS:** носитель GUS-свойства: узел стартует без ОС за десятки миллисекунд и уже умеет думать; рефлекс — «получил задачу → сгенерировал приложение → выполнил в песочнице → записал след».
- **Экосистема:** `ringzero` (Rust `no_std` Limine), `jpr5/llm.asm` (AArch64-порт), `llm.asm-macos`, RISC-V-ветка.

### [infernode-os/infernode](https://github.com/infernode-os/infernode) — InferNode
64-битная ОС на базе Inferno для AI-агентов: каждый агент в своём **namespace** (видит только разрешённые файлы/сервисы), 9P, JIT AMD64/ARM64/RISC-V, 15–30 МБ RAM, старт ~2 с, ~10 МБ на диске, boot на bare metal ARM64/RISC-V.

- **Лицензия:** MIT (по README; проверять LICENSE файл).
- **Что даёт GAS:** песочница (`ns-core`) для агента-юнита; namespace-изоляция = физическая граница для A0–A4.

### [MobtgZhang/AevOS](https://github.com/MobtgZhang/AevOS) — bare-metal ОС с LLM
UEFI-загрузка < 2 с, микроядро C17, LLM-пиллар (GGUF), контейнеры, agent runtime (EventLog, mailbox), self-evolution (planner/corrector/verifier/evolver).

- **Лицензия:** LGPL-2.1. Ранний проект (2★).
- **Что даёт GAS:** альтернативный `asm-core`-подход (C, не NASM); полезно для сравнения архитектур.

## GOS — ИИ-ядро (L4)

### [Indianinnovation/llm-os](https://github.com/Indianinnovation/llm-os) — локальный агентный kernel
«LLM routes intent; sandboxed tools execute; zero egress»: маленькая локальная модель только маршрутизирует интент (3B достаточно), детерминированные инструменты исполняют, каждое решение пишется в **hash-chained audit log**, есть **approval gate** для опасных действий, preflight-проверки (pinning модели и MCP-серверов), FastAPI/HTTP+SSE на localhost.

- **Лицензия:** Apache-2.0. Python, 244 теста. ~1★, последний push июль 2026 → рассматривать как код-референс/скелет.
- **Что даёт GOS:** совпадает с нашей базой: интент → typed action → песочница → журнал; hash-chain = «дело»; approval gate = A0–A4.

### [agiresearch/AIOS](https://github.com/agiresearch/AIOS) — AI Agent Operating System
Ядро-абстракция над LLM/памятью/хранилищем/инструментами: планировщик, context switch, memory management, tool management, SDK.

- **Лицензия:** NOASSERTION (проверить LICENSE). ~6 600★, 936 форков; Python.
- **Что даёт GOS:** справочник архитектуры ресурсов ядра; в MVP не тащим.

### [mak777uh/herness](https://github.com/mak777uh/herness) — агент в изолированной комнате
Личный агент в изолированной Linux-комнате (QEMU) с read-only-инструментами, письменной политикой (часть доказана в Lean 4), append-only журналом и приёмкой по критерию; настольный клиент, Windows-бандл; внутри `parts/`: `flowguard-spec`, `lexspec`, `nomos`, **`VecDHT`** (P2P семантический рандеву на Kademlia).

- **Лицензия:** MIT. ~1★, исследовательский preview; активны 3 из 8 инструментов; многое — план.
- **Что даёт GAS/GOS:** модель «ячейки» (комната+политика+журнал), источник VecDHT для discovery.

### [MikeyBeez/LLMOS](https://github.com/MikeyBeez/LLMOS) — «LLM = CPU»
Детерминированное ядро: fetch-decode-execute-commit, capability-диспетчер, trace + replay, taint-отзыв прав.

- Ранняя версия (4★). **Что даёт:** модель capability/trace для GOS.

### [JosephBerm/XKernel](https://github.com/JosephBerm/XKernel) — микроядро для агентов
Rust-микроядро (21 crate): lifecycle агентов, capability-based security, IPC, память, 22-syscall интерфейс.

- **Лицензия:** Apache-2.0 (по README). 2★. **Что даёт:** пример Rust-микроядра.

## Рантаймы и WASM

| Проект | Что | Слой |
|---|---|---|
| `WASI 0.3.3` + `Wasmtime 46+` | стандарт запуска WASM-ядер (Component Model, async, threads) | L3 (`wasm-core`) |
| `unkernel` | Linux-ядро, скомпилированное в WASM (планировщик, память, ext4, TCP/IP) | L2/L3 |
| `wasmdroid` | Android 17 с WASM-слоем | L2/L3 |
| `tannenbaum-media/tannx` | x86-ОС на ассемблере, «выращиваемая» агентами (GPLv3) | L1–L3 |
| `ringzero` | Rust `no_std` Limine-ОС, запускающая движок llm.asm | L1–L3 |
| [PluralisResearch/lampas](https://github.com/PluralisResearch/lampas) | распределённый инференс: 1T+ параметров пайплайном по GPU в разных странах через публичный интернет; Python, Apache-2.0, research preview (24★, 17.12.2026) | L5/L6: p2p-инференс и веса как сменные блоки (для мощных узлов, не для слабых) |
| [boxd-sh/virtax](https://github.com/boxd-sh/virtax) | платформа виртуализации для микро-VM (KVM, VMM на Rust, собственное хранилище с CoW, live migration, snapshots/«points», eBPF-сети); SDK/CLI/API — Apache-2.0, ядро — PolyForm Noncommercial + small-company exception; 107★ (снимок 16.12.2026) | VM/микроVM-рантайм (`vm-core`/`oci-core`): изоляция и снапшоты там, где контейнера мало |
| [mikhashev/neon-margolus-lab](https://github.com/mikhashev/neon-margolus-lab) | обратимый клеточный автомат Марголуса (Three.js, TypeScript, MIT): `Uint8Array`, таблица переходов, две фазы, двойной буфер, канонический PCM + `pcmSha256`, версии рендера; демо на GitHub Pages | образец бит-точного воспроизводимого ядра для нейромира |
| [luke/open-iov-rs](https://github.com/luke/open-iov-rs) | открытый vGPU для NVIDIA RTX (Linux `vfio-mdev`): эмуляция GSP на хосте, гостям — немодифицированные драйверы Linux/Windows; ядро изоляции на Rust (`no_std`, Verus + Kani), MIT; модуль ядра — GPL. Заявлено: RTX 3090 делится на 4 VM по 4 ГБ (до 16), потеря <1% в CUDA/памяти; проверено на RTX 2080, 3090, 5090, DGX Spark GB10. Ограничения: alpha, драйверы закреплены (`570.144` Linux / `572.83` Windows), ядро хоста ≥ 6.13, срезы VRAM фиксированные, вывода изображения из гостей нет, независимых проверок нет | «один ускоритель — много изолированных каналов»: аппаратная основа горизонтального разделения агентов/юнитов |

## Сводка: триптих

| Часть | Кандидат-опора | Статус |
|---|---|---|
| **GAS** (протокол) | собственный прототип (Python/FastAPI, 117 тестов); L5-образец — dpc-messenger | есть / образец |
| **GOS** (ИИ-ядро) | llm-os (Apache-2.0) + наш Tier-0 (Rust wasm 102 КБ) + сменные веса | кандидаты |
| **GUS** (юнит/ОС) | llm.asm (MIT) + infernode (песочница) | найдены |
