# GAS / GOS / GUS

**Any device → your workspace.** A prototype for sharing computing capabilities across devices you control.

[**По-русски: как устроен триптих**](docs/11-workspace.ru.md) · [Пост за минуту](docs/publication.ru.md) · [Quick start](#quick-start) · [Architecture](docs/11-workspace.md) · [Roadmap](docs/02-status-roadmap.md) · [Tests](https://github.com/maerolove/gas-gos-gus/actions/workflows/tests.yml)

> **Представь:** ты просишь с телефона проверить проект. Домашний ПК проверяет код, сервер собирает приложение, а на ноутбуке ты открываешь результат. Владелец каждого устройства решает, какую работу оно принимает и какими данными можно делиться.

That is the goal. **Today this repository runs a local prototype.** Try the classifier, queue a task and inspect the same state as text or JSON. The phone-to-server workflow is the next integration milestone, not a feature of the current demo.

## One request, three responsibilities

| | Question | Example: “Check this change and build the app.” |
| --- | --- | --- |
| **GOS** · intelligence | What should happen? | Turn intent into explicit, reviewable actions. Use a small classifier for known requests. |
| **GAS** · GNU Adaptive System | Who may do it, and where? | Match the task to an authorized executor, its resource limits and permitted inputs. |
| **GUS** · compute unit | What runs the work? | Describe a compatible runtime and, longer term, a modular hardware unit with its own controller and memory. |

**The distinction that matters:** a machine can report eight CPU threads, offer two to a team and allocate one to a build for ten minutes. Reporting, offering and allocating are different operations. The prototype has a manifest; enforceable offers and leases are planned.

### Two ways to share work

- **Inference.** Route independent requests to different models before attempting to split one model across machines. Measure latency, capacity and cost separately.
- **Development.** Give one executor a Git revision and a bounded task. Let another verify the patch against the same revision. Share the result and its evidence, not the entire chat history.

[Read the illustrated design →](docs/11-workspace.md) · [Публикация на русском →](docs/publication.ru.md)

## Quick start

Use a **fresh local checkout** and Python 3.12 or 3.13 with a virtual environment. No model API key, GPU or Telegram account is needed for the steps below.

```sh
git clone https://github.com/maerolove/gas-gos-gus.git
cd gas-gos-gus
python -m venv .venv
```

Activate it with `source .venv/bin/activate` on bash/zsh or `.\.venv\Scripts\Activate.ps1` in PowerShell. Then:

```sh
python -m pip install -r requirements.txt
python -m pytest -q
python tools/grace_check.py
```

**Run the in-process demo** with the test issuer enabled for that process only:

```sh
# bash / zsh
GAS_AUTH_ISSUE=1 python demo.py
```

```powershell
# PowerShell: the setting is local to the child process
cmd /d /c "set GAS_AUTH_ISSUE=1&& python demo.py"
```

Look for `status: queued`, `surface/state: 200`, `surface/text: 200` and `ok`. **Queued does not mean executed.** The demo uses FastAPI's test client; it does not start a second machine.

**Explore the API locally** with default settings in a clean shell:

```sh
python scripts/run.py --host 127.0.0.1 --port 8110
```

Open [API docs](http://127.0.0.1:8110/docs) or [health](http://127.0.0.1:8110/health). `POST /auth` returns `403 issuer_off` by default. Never enable the test issuer on a shared service. Keep the local execution override off. Without a usable Docker sandbox, automatic container execution must fail rather than silently run on the host.

## Explore the repository

| Start here | Implementation | Further reading |
| --- | --- | --- |
| Protocol | [Manifest](gnu/manifest.py) · [Nodes and tasks](gnu/nodes.py) · [Receipts](gnu/deed.py) | [Terms](docs/00-terms.md) · [Original architecture](docs/01-architecture.md) |
| Intelligence | [Classifier](gnu/classifier.py) · [Typed actions](gnu/actions.py) · [Rust / WASM](core-rs/) | [GOS core](docs/07-gos-core.md) |
| Interfaces | [API](business/app.py) · [CLI](cli/gasctl.py) · [Telegram](bot/gas_bot.py) | [Examples](experiments/) · [Project catalogue](docs/03-projects.md) |
| Verification | [Runner policy](gnu/runner.py) · [Regression tests](gnu/tests/test_runner_failclosed.py) | [Status and next tests](docs/02-status-roadmap.md) · [Security policy](SECURITY.md) |

## Contribute

Bring **one device, one task and one constraint**. For example: “This laptop can run a local model, but the document must stay on the laptop.” [Open an issue](https://github.com/maerolove/gas-gos-gus/issues) with expected behavior and a check someone else can repeat. Please omit credentials, private data and private network addresses. Report security issues [privately](SECURITY.md).

Code: [Apache-2.0](LICENSE) · Text and specifications: [CC BY 4.0](NOTICE). Linked projects retain their own licenses.
