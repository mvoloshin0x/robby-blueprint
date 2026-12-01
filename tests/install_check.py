#!/usr/bin/env python3
"""Проверка развёрнутой папки Робби.

Запуск:  python3 tests/install_check.py путь/к/папке/робби [путь/к/ai-companion-blueprint.md]
Если блюпринт не указан, берётся тот, что лежит в папке.

Проверки:
  I1  все файлы из таблицы «Что создать в папке» на месте
  I2  SETUP.md: этап ready, версия совпадает с блюпринтом
  I3  AGENTS.md и CLAUDE.md ведут к ROBBY.md
  I4  ROBBY.md: каждый упомянутый путь существует, есть разделы «Советники» и «Личные навыки»
  I5  START.md: раздел «Что можно запустить», приглашение на менторскую, все ссылки рабочие
  I6  Совет: council.md ↔ карточки ↔ журналы ↔ ROBBY.md ↔ START.md
  I7  все относительные ссылки во всех .md ведут к существующему файлу и заголовку
  I8  страницы wiki с compile_source: поля updated/last_compile на месте, источник существует
  I9  крылья: в каждом _index и пять залов; у каждого человека радара есть крыло
  I10 радар: JSON читается, число людей = числу строк в radar.md, связи ведут к существующим людям
  I11 журналы: у записей уникальные идентификаторы
  I12 индекс .auto-memory ссылается на существующие файлы
"""
import json, re, sys
from pathlib import Path

RES = []
HALLS = ["_index.md", "facts.md", "events.md", "discoveries.md", "preferences.md", "advice.md"]


def rep(code, ok, msg, level="FAIL"):
    RES.append((code, "PASS" if ok else level, msg))


def slugify(h):
    h = h.strip().lower()
    h = re.sub(r"[^\w\- ]", "", h)
    return re.sub(r"\s+", "-", h)


def anchors(path):
    try:
        return {slugify(re.sub(r"^#+\s*", "", l)) for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("#")}
    except Exception:
        return set()


def install_list(bp_text):
    inst = re.search(r"^## Что создать в папке\n(.*?)^### Что читать в новом чате", bp_text, re.S | re.M).group(1)
    files = []
    for row in re.findall(r"^\| (.+?) \|", inst, re.M):
        items = re.findall(r"`([^`]+)`", row)
        if not items or row.startswith("Файл"):
            continue
        base = ""
        for it in items:
            if "<slug>" in it:
                continue
            if "/" in it.rstrip("/"):
                base = it.rsplit("/", 1)[0] + "/"
                files.append(it)
            elif base.startswith("memory/wiki/") and it.endswith(".md"):
                files.append(base + it)
            elif it.endswith(".md") and "/" not in it and it[0].isupper():
                files.append(it)
    ctx = re.search(r"^\| `memory/context/` \|(.*)$", inst, re.M)
    if ctx:
        files += ["memory/context/" + f for f in re.findall(r"`([\w.-]+\.md)`", ctx.group(1))]
    files += ["memory/archive/planning/%s/" % d for d in "day weekly sprint month quarter year custom".split()]
    return sorted(set(f for f in files if f not in ("memory/wiki/people/",)))


def main(root, bp=None):
    root = Path(root)
    bp = Path(bp) if bp else root / "ai-companion-blueprint.md"
    bp_text = bp.read_text(encoding="utf-8")

    # I1
    need = install_list(bp_text)
    miss = [f for f in need if not (root / f).exists()]
    rep("I1", not miss, f"комплект: {len(need) - len(miss)}/{len(need)}" + (" нет: " + ", ".join(miss) if miss else ""))

    # I2
    setup = (root / "SETUP.md").read_text(encoding="utf-8") if (root / "SETUP.md").exists() else ""
    ver = re.search(r"версия (\d+\.\d+)", bp_text).group(1)
    stage = re.search(r"^[-*\s]*Этап[^:]*:\s*`?(\w+)`?", setup, re.M | re.I)
    stage = stage.group(1) if stage else "?"
    ed = re.search(r"редакция (\d{4}-\d{2}-\d{2})", bp_text)
    ed = ed.group(1) if ed else ""
    ok = stage == "ready" and ver in setup and (not ed or ed in setup)
    rep("I2", ok, f"SETUP.md: этап {stage}, версия {ver} {'есть' if ver in setup else 'не найдена'}" + (f", редакция {ed} {'есть' if ed in setup else 'не найдена'}" if ed else ""))

    # I3
    bad = [n for n in ("AGENTS.md", "CLAUDE.md") if not (root / n).exists() or "ROBBY.md" not in (root / n).read_text(encoding="utf-8")]
    rep("I3", not bad, "указатели: " + ("ок" if not bad else "нет ссылки на ROBBY.md в " + ", ".join(bad)))

    # I4
    robby = (root / "ROBBY.md").read_text(encoding="utf-8") if (root / "ROBBY.md").exists() else ""
    paths = set(re.findall(r"(?<![\w.\-/])((?:skills|memory|radar|templates|\.auto-memory)/[\w/.\-]+\.(?:md|html))", robby))
    miss = sorted(p for p in paths if not (root / p).exists())
    secs = [s for s in ("Советники", "Проекты", "Личные навыки") if not re.search(r"^## .*%s" % s, robby, re.M)]
    rep("I4", not miss and not secs, f"ROBBY.md: путей {len(paths)}" + (", нет файлов: " + ", ".join(miss) if miss else "") + (", нет разделов: " + ", ".join(secs) if secs else ""))

    # I5
    start = (root / "START.md").read_text(encoding="utf-8") if (root / "START.md").exists() else ""
    probs = []
    if "Что можно запустить" not in start:
        probs.append("нет раздела «Что можно запустить»")
    if "менторск" not in start.lower():
        probs.append("нет приглашения на менторскую")
    rep("I5", not probs, "START.md: " + ("ок" if not probs else "; ".join(probs)))

    # I6
    council = (root / "memory/wiki/council.md").read_text(encoding="utf-8") if (root / "memory/wiki/council.md").exists() else ""
    cards = [p for p in (root / "skills/advisers").glob("*") if p.is_dir()]
    def removed(p):
        t = (p / "SKILL.md").read_text(encoding="utf-8") if (p / "SKILL.md").exists() else ""
        return bool(re.search(r"^status:\s*removed|убран[а]? \d{4}-\d{2}-\d{2}", t, re.M | re.I))
    slugs = sorted(p.name for p in cards if not removed(p))
    probs = []
    for s in slugs:
        if not (root / f"skills/advisers/{s}/SKILL.md").exists():
            probs.append(f"{s}: нет карточки")
        if not (root / f"memory/context/advisers/{s}-log.md").exists():
            probs.append(f"{s}: нет журнала")
        if s not in council:
            probs.append(f"{s}: нет в council.md")
        if f"advisers/{s}" not in robby:
            probs.append(f"{s}: нет в ROBBY.md")
    if not slugs:
        probs.append("нет ни одного советника")
    rep("I6", not probs, f"Совет {slugs}: " + ("связан" if not probs else "; ".join(probs)))

    # I7 links
    broken = []
    for md in root.rglob("*.md"):
        if md.name == "ai-companion-blueprint.md" or "templates" in md.parts:
            continue
        txt = md.read_text(encoding="utf-8")
        txt = re.sub(r"```.*?```|~~~.*?~~~", "", txt, flags=re.S)
        for link in re.findall(r"\]\(([^)\s]+)\)", txt):
            if re.match(r"^[a-z]+://|^mailto:|^#", link):
                continue
            target, _, anc = link.partition("#")
            tp = (md.parent / target).resolve()
            if not tp.exists():
                broken.append(f"{md.relative_to(root)} → {link}")
            elif anc and tp.suffix == ".md" and slugify(anc) not in anchors(tp):
                broken.append(f"{md.relative_to(root)} → {link} (нет заголовка)")
    rep("I7", not broken, f"ссылки: " + ("все рабочие" if not broken else f"{len(broken)} битых: " + "; ".join(broken[:8])))

    # I8 frontmatter
    probs = []
    for md in (root / "memory/wiki").rglob("*.md"):
        t = md.read_text(encoding="utf-8")
        fm = re.match(r"^---\n(.*?)\n---", t, re.S)
        if not fm or "compile_source" not in fm.group(1):
            continue
        f = fm.group(1)
        for key in ("updated", "last_compile"):
            if key + ":" not in f:
                probs.append(f"{md.relative_to(root)}: нет {key}")
        for src in re.findall(r"[\"']?(\.\.?/[^\"'\s\]]+)", f):
            target, _, anc = src.partition("#")
            tp = (md.parent / target).resolve()
            if not tp.exists():
                probs.append(f"{md.relative_to(root)}: источник {src} не найден")
            elif anc and slugify(anc) not in anchors(tp):
                probs.append(f"{md.relative_to(root)}: нет заголовка {anc}")
    rep("I8", not probs, "сводки: " + ("источники на месте" if not probs else "; ".join(probs[:8])))

    # I9 wings
    probs = []
    for kind in ("people", "projects"):
        for w in (root / "memory/wiki" / kind).glob("*"):
            if w.is_dir():
                miss = [h for h in HALLS if not (w / h).exists()]
                if miss:
                    probs.append(f"{kind}/{w.name}: нет {', '.join(miss)}")
    projects = [w for w in (root / "memory/wiki/projects").glob("*") if w.is_dir()]
    if not projects:
        probs.append("нет крыла главной темы в projects/")
    rep("I9", not probs, f"крылья: проектов {len(projects)}" + ("" if not probs else "; " + "; ".join(probs[:6])))

    # I10 radar
    probs = []
    html = root / "radar/index.html"
    if html.exists():
        m = re.search(r'id="radar-data">(.*?)</script>', html.read_text(encoding="utf-8"), re.S)
        try:
            data = json.loads(m.group(1))
            ids = {p["id"] for p in data["people"]}
            for a, b in data.get("links", []):
                if a not in ids or b not in ids:
                    probs.append(f"связь {a}–{b} ведёт к несуществующему человеку")
            for p in data["people"]:
                if not (root / f"memory/wiki/people/{p['id']}/_index.md").exists():
                    probs.append(f"у {p['id']} нет крыла")
            radar_md = (root / "memory/wiki/radar.md").read_text(encoding="utf-8")
            for pid in ids:
                if pid not in radar_md:
                    probs.append(f"{pid} есть на карте, но нет в radar.md")
            n = len(ids)
        except Exception as e:
            probs.append(f"JSON не читается: {e}")
            n = "?"
    else:
        probs.append("нет radar/index.html")
        n = "?"
    rep("I10", not probs, f"радар: людей {n}" + ("" if not probs else "; " + "; ".join(probs[:6])))

    # I11 journal ids
    probs = []
    for log in (root / "memory/context").rglob("*-log.md"):
        ids = re.findall(r"^## (\d{4}-\d{2}-\d{2}-[\w-]+)", log.read_text(encoding="utf-8"), re.M)
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            probs.append(f"{log.name}: повтор {', '.join(sorted(dup))}")
    rep("I11", not probs, "журналы: " + ("идентификаторы уникальны" if not probs else "; ".join(probs)))

    # I12 auto-memory
    idx = root / ".auto-memory/MEMORY.md"
    probs = []
    if idx.exists():
        for link in re.findall(r"\]\(([^)]+)\)", idx.read_text(encoding="utf-8")):
            if not (idx.parent / link).exists():
                probs.append(link)
    else:
        probs.append("нет MEMORY.md")
    rep("I12", not probs, "поправки: " + ("индекс рабочий" if not probs else "битые " + ", ".join(probs)))

    w = max(len(c) for c, _, _ in RES)
    for c, s, m in RES:
        print(f"{s:4}  {c:<{w}}  {m}")
    fails = sum(s == "FAIL" for _, s, _ in RES)
    print(f"\nИтого: {len(RES)} проверок, FAIL {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
