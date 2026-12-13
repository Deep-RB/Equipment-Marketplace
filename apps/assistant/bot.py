"""The rule-based visitor assistant: a Python port of the prototype's
makron/web/src/demo/bot.ts. No AI service: keywords in bot.json pick a sector,
a machine type, a place, a budget and on-site / off-site use, and only listed
machines are ever recommended."""
import json
import re
from functools import lru_cache
from pathlib import Path

BENGALI = re.compile("[ঀ-৿]")
BN_DIGITS = "০১২৩৪৫৬৭৮৯"
GENERIC_WORDS = {"machine", "machines", "need", "rent", "want", "with", "for", "factory", "equipment"}
GENERIC_TERMS = ["machine", "machinery", "equipment", "factory", "production", "মেশিন", "যন্ত্র", "কারখানা"]


@lru_cache(maxsize=1)
def keywords():
    return json.loads((Path(__file__).with_name("bot.json")).read_text(encoding="utf-8"))


def clean(text):
    text = str(text or "").lower()
    text = "".join(str(BN_DIGITS.index(c)) if c in BN_DIGITS else c for c in text)
    return " ".join(text.split())


@lru_cache(maxsize=2048)
def _pattern(term):
    return re.compile(r"(?<![a-z])" + re.escape(term) + r"(?:s|es)?(?![a-z])")


def has(text, term):
    """A whole-word match (a plural ending allowed); Bangla terms match anywhere."""
    if BENGALI.search(term):
        return term in text
    return bool(_pattern(term).search(text))


def redact(text):
    """What the log keeps: emails and long numbers masked, at most 200 characters."""
    text = re.sub(r"\S+@\S+", "[email]", text)
    text = re.sub(r"\+?[\d০-৯][\d০-৯\s-]{6,}[\d০-৯]", "[number]", text)
    return text[:200]


def fill(template, values):
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), "")), template)


def classify(text):
    K = keywords()
    owners = {}
    for c in K["categories"]:
        for term in c["terms"]:
            owners.setdefault(term, set()).add(c["industry"])
    scores, cats = {}, {}
    for sector, terms in K["sectors"].items():
        n = 3 * sum(1 for term in terms if has(text, term))
        if n:
            scores[sector] = n
    for c in K["categories"]:
        n = sum(4 if len(owners[term]) == 1 else 2 for term in c["terms"] if has(text, term))
        if n and n > cats.get(c["industry"], (0, ""))[0]:
            cats[c["industry"]] = (n, c["name"])
    best = {}
    for sector, (n, name) in cats.items():
        scores[sector] = scores.get(sector, 0) + n
        best[sector] = name
    return scores, best


BUDGET = (
    re.compile(r"(?:under|below|within|less than|up to|max(?:imum)?|budget(?: is| of)?)\s*(?:৳|tk\.?|bdt|taka)?\s*(\d[\d,]*)\s*(k\b)?"),
    re.compile(r"(?:৳|tk\.?|bdt)\s*(\d[\d,]*)\s*(k\b)?"),
    re.compile(r"(\d[\d,]*)\s*(k)?\s*(?:taka|tk\b|bdt|টাকা)"),
)


def filters(text, districts):
    K = keywords()
    out = {}
    for name in districts:
        if has(text, name.lower()) or (K["places"].get(name) and K["places"][name] in text):
            out["location"] = name
    for alias, name in K["aliases"].items():
        if has(text, alias):
            out["location"] = name
    for pattern in BUDGET:
        m = pattern.search(text)
        if m:
            value = int(m.group(1).replace(",", "") or 0) * (1000 if m.group(2) else 1)
            if 100 <= value <= 10**9:
                out["budget"] = value
            break
    if any(has(text, term) for term in K["offsite"]):
        out["mode"] = "offsite"
    elif any(has(text, term) for term in K["onsite"]):
        out["mode"] = "onsite"
    return out


def safe_context(context, industries, districts):
    """Keep only known values from the context the browser sends back."""
    K = keywords()
    c = context if isinstance(context, dict) else {}
    out = {}
    if c.get("industry") in industries:
        out["industry"] = c["industry"]
    if out.get("industry") and any(x["industry"] == out["industry"] and x["name"] == c.get("category")
                                   for x in K["categories"]):
        out["category"] = c["category"]
    if c.get("location") in districts:
        out["location"] = c["location"]
    budget = c.get("budget")
    if isinstance(budget, int) and not isinstance(budget, bool) and 100 <= budget <= 10**9:
        out["budget"] = budget
    if c.get("mode") in ("onsite", "offsite"):
        out["mode"] = c["mode"]
    return out


def respond(message, language, context, machines, industries, districts):
    """machines: dicts with id, name, brand, model, industry, category, district,
    division, place, per_day (paisa or None), mode, rating, available_today.
    Returns the prototype's answer: reply, outcome, engine, lang, context,
    machines, links (label, explore filters or a page name) and options."""
    K = keywords()
    text = clean(message)
    lang = "bn" if BENGALI.search(message) or language == "bn" else "en"
    T = K["text"][lang]

    def sector_name(s):
        return K["sectorBn"].get(s, s) if lang == "bn" else s

    def cat_name(c):
        return K["categoryBn"].get(c, c) if lang == "bn" else c

    ctx = safe_context(context, industries, districts)
    fresh = filters(text, districts)
    scores, best = classify(text)

    def out(reply, outcome, found=(), links=(), options=(), c=None):
        return {"reply": reply, "outcome": outcome, "engine": "rules", "lang": lang,
                "context": ctx if c is None else c, "machines": list(found),
                "links": [{"label": label, "to": to} for label, to in links],
                "options": [{"label": label, "send": send} for label, send in options]}

    sectors = [s for s in industries if K["sectors"].get(s)]   # every sector but "Other"

    def chips(names):
        return [(sector_name(s), sector_name(s)) for s in names]

    intent = next((name for name, terms in K["intents"].items() if any(has(text, t) for t in terms)), None)
    if intent == "list":
        return out(T["list"], "info", links=[(T["register"], {"page": "register"})])
    exact = next((s for s in industries if text in (clean(s), clean(K["sectorBn"].get(s, s)))), None)
    if exact:
        scores, best = {exact: 99}, {}

    industry = category = ""
    if scores:
        top = max(scores.values())
        tied = [s for s in industries if scores.get(s) == top]
        if len(tied) > 1 and ctx.get("industry") in tied:
            tied = [ctx["industry"]]
        if len(tied) > 1:
            rest = {k: v for k, v in ctx.items() if k not in ("industry", "category")}
            return out(T["clarify_between"], "clarify", options=chips(tied), c={**rest, **fresh})
        industry = tied[0]
        category = best.get(industry, "")      # naming a sector again widens the search
    else:
        words = [w for w in re.findall(r"[a-z0-9-]{4,}", text) if w not in GENERIC_WORDS]
        named = [m for m in machines
                 if any(has(f"{m['name']} {m.get('brand') or ''} {m.get('model') or ''}".lower(), w) for w in words)]
        if named:
            first = named[0]["industry"]
            return out(fill(T["found"], {"sector": sector_name(first)}), "matched", named[:4],
                       [(T["view"], {"industry": first})], c={"industry": first})
        if intent in ("payment", "verify"):
            return out(T[intent], "info", links=[(T["how"], {"page": "how"})])
        if fresh and ctx.get("industry"):
            industry, category = ctx["industry"], ctx.get("category", "")
        elif intent in ("greet", "thanks"):
            return out(T[intent], "info", options=chips(sectors) if intent == "greet" else [])
        else:
            generic = any(has(text, w) for w in GENERIC_TERMS) or bool(fresh)
            return out(T["clarify" if generic else "unknown"], "clarify", options=chips(sectors),
                       c={**ctx, **fresh})

    keep = {k: ctx[k] for k in ("location", "budget", "mode") if k in ctx}
    keep.update(fresh)
    keep["industry"] = industry
    if category:
        keep["category"] = category
    pool = [m for m in machines if m["industry"] == industry]
    wanted = [m for m in pool if m["category"] == category] if category else pool
    place, budget, mode = keep.get("location"), keep.get("budget"), keep.get("mode")

    def fits(m):
        return ((not place or place in (m.get("district"), m.get("division")) or place.lower() in (m.get("place") or "").lower())
                and (not budget or (m.get("per_day") is not None and m["per_day"] <= budget * 100))
                and (not mode or m.get("mode") in (mode, "both")))

    def order(items):
        return sorted(items, key=lambda m: (not m.get("available_today"), -(m.get("rating") or 0), m["id"]))[:4]

    link = {"industry": industry}
    if category and wanted:
        link["category"] = category
    values = {"sector": sector_name(industry), "category": cat_name(category)}
    restart = [(T["start"], "")]
    if not pool:
        return out(fill(T["none_sector"], values), "none", links=[(T["industries"], {"page": "industries"})],
                   options=restart, c=keep)
    if category and not wanted:
        return out(fill(T["none_category"], values) + " " + fill(T["others"], values), "none", order(pool),
                   [(T["view"], {"industry": industry})], restart, keep)
    found = [m for m in wanted if fits(m)]
    if not found:
        said = []
        if place:
            said.append(fill(T["in"], {"place": K["places"].get(place, place) if lang == "bn" else place}))
        if budget:
            said.append(fill(T["budget"], {"budget": f"{budget:,}"}))
        if mode:
            said.append(T[mode])
        loose = {"industry": industry}
        if keep.get("category"):
            loose["category"] = keep["category"]
        return out(fill(T["none_filter"], {"filters": T["and"].join(said)}) + " " + fill(T["unfiltered"], values),
                   "none", order(wanted), [(T["view"], link)], restart, loose)
    if place:
        link["location"] = place
    if budget:
        link["max"] = budget
    if mode:
        link["mode"] = mode
    key = "category" if category else f"found_{industry}" if f"found_{industry}" in T else "found"
    return out(fill(T[key], values), "matched", order(found),
               [(T["view_filtered"] if len(link) > 1 else T["view"], link)], restart, keep)
