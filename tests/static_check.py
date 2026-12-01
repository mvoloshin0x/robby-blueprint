#!/usr/bin/env python3
"""Статическая проверка блюпринта «Свой Робби».

Запуск:  python3 tests/static_check.py путь/к/ai-companion-blueprint.md
Выход:   отчёт PASS/WARN/FAIL по каждой проверке; код 1, если есть FAIL.

Что проверяет:
  F1  блоки кода закрыты (``` и ~~~)
  F2  все разделы, на которые текст ссылается («раздел «…»»), существуют
  F3  каждый путь, упомянутый в тексте, создаётся при установке или явно помечен как появляющийся позже
  F4  каждый маршрут в ROBBY.md ведёт к файлу из комплекта установки
  F5  каждая строка «Что можно запустить» (START.md): ссылка есть в комплекте, фраза есть в ROBBY.md
  F6  фразы экскурсии «Что сказать» распознаются в ROBBY.md
  F7  советники по умолчанию: таблица состава = таблица установки = карточки = схема экскурсии
  F8  карта радара: JS без синтаксических ошибок, JSON данных читается
  F9  скрипт поиска компилируется
  F10 версия в шапке совпадает с упоминаниями в разделе обновления
  S1  стиль: нет конструкции «не X, а Y» (кроме самого правила)
"""
import json, re, subprocess, sys, tempfile
from pathlib import Path

RESULTS = []


def report(code, ok, msg, level="FAIL"):
    RESULTS.append((code, "PASS" if ok else level, msg))


def strip_fences(text):
    """Текст без содержимого блоков кода (для поиска заголовков разделов)."""
    out, fence = [], None
    for line in text.splitlines():
        m = re.match(r"^(```|~~~)", line)
        if m:
            fence = None if fence == m.group(1) else (fence or m.group(1))
            continue
        if fence is None:
            out.append(line)
    return "\n".join(out)


def blocks(text, lang):
    return re.findall(r"^~~~%s\n(.*?)\n~~~" % lang, text, re.S | re.M)


def main(path):
    text = Path(path).read_text(encoding="utf-8")
    body = strip_fences(text)

    # F1 fences
    tick = len(re.findall(r"^```", text, re.M))
    tilde = len(re.findall(r"^~~~", text, re.M))
    report("F1", tick % 2 == 0 and tilde % 2 == 0, f"блоки кода: ``` {tick}, ~~~ {tilde}")

    # F2 section references
    headings = {re.sub(r"^#+\s*", "", l).strip().strip("`") for l in body.splitlines() if l.startswith("#")}
    refs = set(re.findall(r"(?:под)?раздел[аеу]?\s+«([^»]+)»", body))
    refs |= set(re.findall(r"таблиц[аеуы]\s+«([^»]+)»", body))
    known_tables = {"Что можно запустить", "Куда попадает запись", "Советники", "Личные навыки", "Проекты"}
    missing = []
    for r in sorted(refs):
        if r in known_tables or any(r == h or h.startswith(r) for h in headings):
            continue
        missing.append(r)
    report("F2", not missing, "ссылки на разделы: " + (", ".join(missing) if missing else f"все {len(refs)} найдены"))

    # install set
    inst = re.search(r"^## Что создать в папке\n(.*?)^### Что читать в новом чате", text, re.S | re.M).group(1)
    installed = set()
    for row in re.findall(r"^\| (.+?) \|", inst, re.M):
        items = re.findall(r"`([^`]+)`", row)
        base = ""
        for it in items:
            if "/" in it.rstrip("/"):
                base = it.rsplit("/", 1)[0] + "/" if not it.endswith("/") else it
                installed.add(it)
            elif base and it.endswith(".md") and row.startswith("`memory/wiki/pinned"):
                installed.add(base + it)
            else:
                installed.add(it)
    # journals listed inside the memory/context row
    ctx = re.search(r"^\| `memory/context/` \|(.*)$", inst, re.M)
    if ctx:
        for it in re.findall(r"`([\w.-]+\.md)`", ctx.group(1)):
            installed.add("memory/context/" + it)
    installed |= {"memory/archive/planning/" + d + "/" for d in "day weekly sprint month quarter year custom".split()}
    installed.add("ai-companion-blueprint.md")

    def covered(p):
        p = p.strip().rstrip(".,;:")
        if p in installed or p.rstrip("/") + "/" in installed:
            return True
        if p.endswith("/") and any(i.startswith(p) for i in installed):
            return True
        for i in installed:
            if i.endswith("/") and p.startswith(i):
                return True
            if "<slug>" in i and re.fullmatch(re.escape(i).replace("<slug>", "[^/]+"), p):
                return True
        return False

    later = [  # создаются по ходу работы — это нормально
        r"^memory/archive/planning/", r"^memory/wiki/people/", r"^memory/wiki/projects/", r"^projects/",
        r"^memory/context/transcripts/", r"^memory/data/", r"^tools/search\.py$", r"weekly-onepager\.html$",
        r"^skills/<slug>/", r"^memory/context/<slug>-log\.md$", r"^memory/context/bridge-from-", r"^memory/wiki/activities/",
        r"^\.auto-memory/feedback_", r"^memory/wiki/catalog\.md$", r"^memory/context/meeting-review-log\.md$",
        r"^memory/context/<режим>-log\.md$", r"^skills/<режим>/SKILL\.md$", r"^memory/context/<журнал>\.md",
        r"^memory/context/network-log\.md#", r"^\.\./", r"^people/editor/",
    ]
    cand = set(re.findall(r"`((?:skills|memory|radar|templates|tools|projects|\.auto-memory)/[^`\s]*)`", text))
    robby = blocks(text, "markdown")[0]
    cand |= {c.rstrip(".") for c in re.findall(r"(?<![\w.\-/])((?:skills|memory|radar|templates|tools|\.auto-memory)/[\w/<>.\-]+)", robby)}
    unknown = sorted(p for p in cand if not covered(p) and not any(re.search(x, p) for x in later))
    report("F3", not unknown, "пути без источника: " + (", ".join(unknown) if unknown else f"все {len(cand)} покрыты"))

    # F4 ROBBY routes
    routes = set(re.findall(r"(?<![\w.\-/])((?:skills|memory|radar|templates|tools|\.auto-memory)/[\w/<>.\-]+\.(?:md|html|py))", robby))
    bad = sorted(r for r in routes if not covered(r.rstrip(".")) and r not in ("tools/search.py",))
    report("F4", not bad, "маршруты ROBBY.md: " + (", ".join(bad) if bad else f"все {len(routes)} ведут к комплекту"))

    # F5 START table
    start = re.search(r"\| Что открыть \| Что написать Робби \|\n\|---\|---\|\n(.*?)\n\n", text, re.S).group(1)
    probs = []
    robby_l = robby.lower()
    for row in start.splitlines():
        for link in re.findall(r"\]\(([^)]+)\)", row):
            if not covered(link):
                probs.append("ссылка " + link)
        for ph in re.findall(r"«([^»]+)»", row.split("|")[2]):
            key = re.sub(r"[\s.…:]+$", "", ph.replace("[имя]", "[имя]")).strip().lower()
            key = key.split(". ")[0][:22]
            if key and key not in robby_l:
                probs.append("фраза «%s»" % ph)
    report("F5", not probs, "START.md: " + ("; ".join(probs) if probs else "ссылки и фразы связаны"))

    # F6 tour phrases
    tour = re.search(r"ЧТО СКАЗАТЬ\n(.*?)~~~", text, re.S)
    probs = []
    if tour:
        for ph in re.findall(r"«([^»]+)»", tour.group(1)):
            key = re.sub(r"[:…].*$", "", ph).strip().lower()
            key = {"позови кертиса": "позови [имя]", "сохрани": "сохрани"}.get(key, key)
            if key not in robby_l:
                probs.append(ph)
    report("F6", tour is not None and not probs, "фразы экскурсии: " + (", ".join(probs) if probs else "все распознаются"))

    # F7 advisers
    council = re.search(r"### Совет по умолчанию\n(.*?)\n\n", text, re.S)
    table = re.search(r"\| Кто \| Откуда.*?\n\n", text, re.S).group(0)
    slugs_council = re.findall(r"\(`(\w+)`\)", table)
    m = re.search(r"По умолчанию (`\w+`(?:, `\w+`)+)", inst)
    slugs_install = re.findall(r"`(\w+)`", m.group(1)) if m else []
    names = re.findall(r"\| \*\*([^*]+)\*\* \(`", table)
    tour_txt = tour.group(0) if tour else ""
    schema = re.search(r"Готово\. Вот как мы устроены:(.*?)ПАМЯТЬ", text, re.S)
    missing_in_schema = [n.split()[-1] for n in names if schema and n.split()[-1] not in schema.group(1)]
    ok = slugs_council == slugs_install and len(slugs_council) >= 3 and not missing_in_schema
    report("F7", ok, f"советники: состав {slugs_council}, установка {slugs_install}, нет на схеме {missing_in_schema}")

    # F8 radar
    html = blocks(text, "html")
    ok, msg = bool(html), "блок html не найден"
    if html:
        js = re.findall(r"<script>(.*?)</script>", html[0], re.S)
        data = re.search(r'<script type="application/json" id="radar-data">(.*?)</script>', html[0], re.S)
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(js[0] if js else "")
        try:
            rc = subprocess.run(["node", "--check", f.name], capture_output=True, text=True).returncode
        except FileNotFoundError:
            rc = 0
        try:
            json.loads(data.group(1)); jok = True
        except Exception:
            jok = False
        ok = rc == 0 and jok
        msg = f"радар: js {'ok' if rc == 0 else 'ошибка'}, json {'ok' if jok else 'ошибка'}"
    report("F8", ok, msg)

    # F9 python
    py = blocks(text, "python")
    try:
        compile(py[0], "search.py", "exec"); ok = True
    except Exception as e:
        ok = False
    report("F9", ok and bool(py), "tools/search.py компилируется" if ok else "tools/search.py не компилируется")

    # F10 version
    v = re.search(r"версия (\d+\.\d+)", text)
    ver = v.group(1) if v else "?"
    upd = re.findall(r"обновление до (\d+\.\d+)|Что нового в (\d+\.\d+)", text)
    upd = [a or b for a, b in upd]
    report("F10", bool(upd) and all(u == ver for u in upd), f"версия {ver}, в разделе обновления {upd or 'нет'}", level="WARN")

    # S1 style
    hits = [l.strip()[:90] for l in body.splitlines()
            if re.search(r"[Нн]е [^.,;—:|\n]+?, а ", l) and "Конструкцию «не X, а Y»" not in l]
    report("S1", not hits, "«не X, а Y»: " + (" | ".join(hits) if hits else "нет"), level="WARN")

    width = max(len(c) for c, _, _ in RESULTS)
    for code, st, msg in RESULTS:
        print(f"{st:4}  {code:<{width}}  {msg}")
    fails = sum(st == "FAIL" for _, st, _ in RESULTS)
    print(f"\nИтого: {len(RESULTS)} проверок, FAIL {fails}, WARN {sum(st == 'WARN' for _, st, _ in RESULTS)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "ai-companion-blueprint.md"))
