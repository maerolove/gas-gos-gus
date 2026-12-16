# GRACE-MARKUP: v21.0
# MODULE: summary
# PURPOSE: Экстрактивная выжимка без моделей: частота слов + позиция предложения.
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: re, collections

"""Экстрактивная выжимка без моделей: частота слов + позиция предложения."""
from __future__ import annotations

import re
from collections import Counter

STOP = set("""и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только ее мне
было вот от меня еще нет о из ему теперь когда даже ну вдруг ли если уже или ни быть был него до вас нибудь
опять уж вам ведь там потом себя ничего ей может они тут где есть надо ней для мы тебя их чем была сам чтоб
без будто чего раз тоже себе под будет ж тогда кто этот того потому этого какой совсем ним здесь этом один
почти мой тем чтобы нее сейчас были куда зачем всех никогда можно при наконец два об другой хоть после над
больше тот через эти нас про всего них какая много разве три эту моя впрочем хорошо свою этой перед иногда
лучше чуть том нельзя такой им более всегда конечно всю между""".split())


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) > 20]


def summarize(text: str, max_sentences: int = 5) -> str:
    sents = sentences(text)
    if len(sents) <= max_sentences:
        return text.strip()
    words = re.findall(r"[а-яa-zё]{4,}", text.lower())
    freq = Counter(w for w in words if w not in STOP)
    if not freq:
        return " ".join(sents[:max_sentences])
    top = max(freq.values())
    scores = []
    for i, s in enumerate(sents):
        ws = re.findall(r"[а-яa-zё]{4,}", s.lower())
        score = sum(freq.get(w, 0) / top for w in ws) / (len(ws) ** 0.5 or 1)
        score *= 1.0 + (0.15 if i == 0 else 0) + (0.1 if i == len(sents) - 1 else 0)
        scores.append((score, i, s))
    chosen = sorted(scores, key=lambda x: -x[0])[:max_sentences]
    return " ".join(s for _, _, s in sorted(chosen, key=lambda x: x[1]))
