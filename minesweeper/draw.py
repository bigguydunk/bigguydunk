"""Draws a self-playing Minesweeper from a GitHub contribution graph. Days with contributions are the mines."""
import json, math, os, sys, urllib.request
from collections import defaultdict, deque

P, S = 14, 11  # cell pitch and cell size, same as GitHub's graph
HUD = 34
THEMES = {
    "dark": dict(levels=["#151b23", "#033a16", "#196c2e", "#2ea043", "#56d364"], tile="#3a4350", hi="#5a6675", lo="#1f262f",
                 ink="#f0f6fc", nums=["#58a6ff", "#3fb950", "#ff7b72", "#bc8cff", "#e3a63f"]),
    "light": dict(levels=["#eff2f5", "#aceebb", "#4ac26b", "#2da44e", "#116329"], tile="#c9d1d9", hi="#eef2f6", lo="#98a3af",
                  ink="#1f2328", nums=["#0969da", "#1a7f37", "#cf222e", "#8250df", "#9a6700"]),
}
DIGITS = ["111101101101111", "010110010010111", "111001111100111", "111001011001111", "101101111001001",
          "111100111001111", "111100111101111", "111001001001001", "111101111101111"]
SEGMENTS = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg"]
LED = dict(a="M2 1H8L6.6 2.6H3.4Z", g="M2 9L3.3 8.2H6.7L8 9 6.7 9.8H3.3Z", d="M2 17H8L6.6 15.4H3.4Z", f="M1 2L2.6 3.6V7.4L1 8.4Z",
           b="M9 2L7.4 3.6V7.4L9 8.4Z", e="M1 9.6L2.6 10.6V14.4L1 16Z", c="M9 9.6L7.4 10.6V14.4L9 16Z")


def fetch(user):
    q = "query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{weeks{contributionDays{contributionCount weekday}}}}}}"
    r = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": q, "variables": {"u": user}}).encode(),
                               {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "minesweeper"})
    return json.load(urllib.request.urlopen(r, timeout=30))["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]


def play(cells):
    """Plays from the visible numbers only. Returns moves [(time, cell, kind)], opened {cell: time}, flags {cell: time}, numbers, win time."""
    mines = {k for k, n in cells.items() if n}
    around = {k: [(k[0] + a, k[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if (a or b) and (k[0] + a, k[1] + b) in cells] for k in cells}
    count = {k: sum(m in mines for m in around[k]) for k in cells}
    opened, flags, moves = {}, {}, []

    def reveal(k, t):  # opens a square, and everything around it while the number is 0
        assert k not in mines
        queue, last = deque([(k, t)]), t
        opened[k] = t
        while queue:
            k, last = queue.popleft()
            for m in around[k] if count[k] == 0 else []:
                if m not in opened:
                    opened[m] = last + .03
                    queue.append((m, last + .03))
        return last

    def think():  # what the open numbers prove: safe squares, mines, and how likely each square is to be a mine
        rules = set()
        for k in opened:
            hidden = frozenset(m for m in around[k] if m not in opened and m not in flags)
            if hidden:
                rules.add((hidden, count[k] - sum(m in flags for m in around[k])))
        safe, found = set(), set()
        for hidden, n in rules:
            safe |= hidden if n == 0 else set()
            found |= hidden if n == len(hidden) else set()
        if not safe and not found:  # compare two numbers that share squares
            for a, n in rules:
                for b, m in rules:
                    if a < b and m - n in (0, len(b - a)):
                        (found if m - n else safe).update(b - a)
        risk = defaultdict(float)
        for hidden, n in rules:
            for m in hidden:
                risk[m] = max(risk[m], n / len(hidden))
        return safe, found, risk

    middle = (max(k[0] for k in cells) / 2, 3)
    first = min((k for k in cells if k not in mines), key=lambda k: (count[k] > 0, math.dist(k, middle)))
    t, here = 2.0, first
    moves.append((t, first, "open"))
    busy = reveal(first, t + .04)
    while len(opened) < len(cells) - len(mines):
        safe, found, risk = think()
        hidden = [k for k in cells if k not in opened and k not in flags]
        if len(flags) == len(mines):
            safe = set(hidden)
        # a number with all its mines flagged opens the rest of its neighbours in one click
        chords = {k for k in opened if count[k] and any(m in safe for m in around[k]) and sum(m in flags for m in around[k]) == count[k]}
        near = {m for k in chords for m in around[k]}
        options = [(math.dist(here, k), k, "chord") for k in chords] + [(math.dist(here, k), k, "flag") for k in found]
        options += [(math.dist(here, k), k, "open") for k in safe - near]
        pause = .13
        if options:
            _, k, kind = min(options)
        else:  # nothing is certain: take the least risky square, after a moment of thought
            left = (len(mines) - len(flags)) / len(hidden)
            k, kind, pause = min((k for k in hidden if k not in mines), key=lambda k: (round(risk.get(k, left), 2), math.dist(here, k))), "guess", .7
        t = max(t, busy + (.25 if busy - t > .15 else 0)) + pause + min(math.dist(here, k) * .035, .45)
        moves.append((t, k, kind))
        here = k
        if kind == "flag":
            assert k in mines
            flags[k] = busy = t + .04
        else:
            for m in [m for m in around[k] if m not in opened and m not in flags] if kind == "chord" else [k]:
                if m not in opened:
                    busy = max(busy, reveal(m, t + .04))
    win = max(opened.values()) + .1
    flags.update({k: win for k in mines if k not in flags})  # the game flags what is left
    assert set(opened) | mines == set(cells) and not set(opened) & mines
    return moves, opened, flags, count, win


def draw(weeks, theme):
    c = THEMES[theme]
    cells = {(i, d["weekday"]): d["contributionCount"] for i, w in enumerate(weeks) for d in w["contributionDays"]}
    moves, opened, flags, count, win = play(cells)
    width, end, T, css, names = len(weeks) * P - 3, win + 2.5, win + 4.5, [], {}
    pct = lambda t: f"{min(max(t / T * 100, 0), 100):.2f}%"

    def show(on, off, fade=.05):  # CSS class for something visible between two moments
        key = (round(on, 2), round(off, 2), fade)
        if key not in names:
            n = names[key] = f"s{len(names)}"
            start = "" if on <= 0 else f"0%,{pct(on)}{{opacity:0}}"
            stop = "" if off >= T else f"{pct(off + fade)},100%{{opacity:0}}"
            css.append(f"@keyframes {n}{{{start}{pct(on + fade) if on > 0 else '0%'},{pct(off)}{{opacity:1}}{stop}}}.{n}{{animation:{n} {T:.2f}s infinite;opacity:{int(on <= 0)}}}")
        return names[key]

    level = lambda n: 0 if n == 0 else 1 if n < 3 else 2 if n < 6 else 3 if n < 10 else 4
    square = lambda k, f: f'<rect x="{k[0] * P}" y="{k[1] * P}" width="{S}" height="{S}" rx="2" fill="{f}"/>'
    use = lambda i, k: f'<use href="#{i}" x="{k[0] * P}" y="{k[1] * P}"/>'
    digit = lambda n: "".join(f"M{2.6 + i % 3 * 2} {.6 + i // 3 * 2}h2v2h-2z" for i, b in enumerate(DIGITS[n]) if b == "1")
    out = [f'<defs><g id="t"><rect width="{S}" height="{S}" rx="1.5" fill="{c["lo"]}"/><path d="M0 1.5Q0 0 1.5 0H11L9 2H2V9L0 11Z" fill="{c["hi"]}"/>'
           f'<rect x="1.8" y="1.8" width="7.4" height="7.4" fill="{c["tile"]}"/></g><g id="f"><path d="M4 2V9.4M2.2 9.4H7" stroke="{c["ink"]}" stroke-width="1.4"/>'
           '<path d="M3.6 .8L10 3.7 3.6 6.6Z" fill="#ff4d42"/></g>'
           + "".join(f'<path id="n{n}" d="{digit(n)}" fill="{c["nums"][min(n, 5) - 1]}"/>' for n in range(1, 9)) + "</defs>"]
    out += [square(k, c["levels"][level(n)]) for k, n in cells.items()]
    # the open board, then the tiles that cover it, then the flags
    out.append(f'<g class="{show(1, end, .2)}">' + "".join(square(k, c["levels"][0]) + (use(f"n{count[k]}", k) if count[k] and k in opened else "") for k in cells) + "</g>")
    groups = defaultdict(list)
    for k in cells:
        groups[(.8 + k[0] * .006, opened.get(k, end))].append(k)
    out += [f'<g class="{show(a, b)}">{"".join(use("t", k) for k in ks)}</g>' for (a, b), ks in groups.items()]
    out += [f'<g class="{show(t, end)}">{use("f", k)}</g>' for k, t in flags.items()]
    # mine counter, face and timer
    top = 7 * P + 9
    led = lambda n: "".join(f'<path transform="translate({3 + i * 12} 3)" d="{"".join(LED[s] for s in SEGMENTS[int(ch)])}"/>' for i, ch in enumerate(f"{min(n, 999):03d}"))
    panel = lambda x, body: f'<g transform="translate({x} {top})"><rect width="40" height="24" rx="3" fill="#1a0505"/><g fill="#ff3b30">{body}</g></g>'
    marks = [-1] + sorted(set(flags.values())) + [end]
    left = lambda t: sum(f > t for f in flags.values())
    out.append(panel(0, "".join(f'<g class="{show(a, b, .01)}">{led(left(a))}</g>' for a, b in zip(marks, marks[1:]))
                     + f'<g class="{show(end, T, .01)}">{led(len(flags))}</g>'))
    start = moves[0][0]
    secs = [start + i for i in range(1, math.ceil(win - start))]
    out.append(panel(width - 40, f'<g class="{show(-1, (secs + [end])[0], .01)}">{led(0)}</g>' + "".join(
        f'<g class="{show(t, (secs + [end])[i + 1], .01)}">{led(i + 1)}</g>' for i, t in enumerate(secs)) + f'<g class="{show(end, T, .01)}">{led(0)}</g>'))
    face = f'<g transform="translate({width / 2} {top + 12})">'
    dark = 'fill="none" stroke="#111" stroke-width="1.5" stroke-linecap="round"'
    out.append(f'{face}<circle r="12" fill="#f7cb45" stroke="#111" stroke-width="1.3"/><g class="{show(-1, win, .01)}"><circle cx="-4" cy="-3" r="1.7"/><circle cx="4" cy="-3" r="1.7"/>'
               f'<path d="M-5.5 3Q0 8.5 5.5 3" {dark}/></g><g class="{show(win, end, .01)}"><path d="M-11-5H11M-8.5-5H-1V-2.4Q-4.7 2.2-8.5-2.4ZM1-5H8.5V-2.4Q4.7 2.2 1-2.4Z" stroke="#111" stroke-width="1.2"/>'
               f'<path d="M-5.5 4Q0 9 5.5 4" {dark}/></g><g class="{show(end, T, .01)}"><circle cx="-4" cy="-3" r="1.7"/><circle cx="4" cy="-3" r="1.7"/><path d="M-5.5 3Q0 8.5 5.5 3" {dark}/></g></g>')
    # the cursor
    at = lambda t, x, y, s=1: f"{pct(t)}{{transform:translate({x:.0f}px,{y:.0f}px) scale({s})}}"
    mid = lambda k: (k[0] * P + 5, k[1] * P + 5)
    away = (width + 20, top)
    keys, before = [at(0, *away), at(1.1, *away)], 1.2
    last = moves[0][1]
    for t, k, kind in moves:
        # rest on the last square, move, press
        go = max(before, t - .1 - min(.5, .06 + math.dist(k, last) * .035)) if before > 1.2 else 1.2
        keys += ([at(go, *mid(last))] if before > 1.2 else []) + [at(t - .05, *mid(k)), at(t, *mid(k), .82), at(t + .05, *mid(k))]
        before, last = t + .06, k
    keys += [at(win + .6, *mid(last)), at(win + 1.4, *away), at(T, *away)]
    css.append(f"@keyframes cur{{{''.join(keys)}}}.cur{{animation:cur {T:.2f}s infinite ease-in-out}}")
    css.append("@media (prefers-reduced-motion:reduce){*{animation:none!important}.cur{opacity:0}}")
    out.append('<g class="cur"><path d="M0 0V17L4.2 13.2 7 19.5 10 18.2 7.2 12.2H13Z" fill="#fff" stroke="#111" stroke-width="1.3" stroke-linejoin="round"/></g>')
    label = f"Minesweeper played on a GitHub contribution graph, with {len(flags)} active days as the mines"
    stats = f"{T:.1f}s, {len(moves)} moves, {sum(m[2] == 'guess' for m in moves)} guesses"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3 -3 {width + 6} {top + HUD - 4}" role="img" aria-label="{label}">'
            f'<style>{"".join(css)}</style>{"".join(out)}</svg>'), stats


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    weeks = fetch(sys.argv[1])
    for size, part in (("wide", weeks), ("phone", weeks[-26:])):
        if len({d["contributionCount"] > 0 for w in part for d in w["contributionDays"]}) < 2:
            continue  # all mines or none, no game: keep the previous picture
        for theme in THEMES:
            svg, stats = draw(part, theme)
            with open(os.path.join(here, f"{size}-{theme}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(svg)
        print(f"{size}: {stats}, {len(svg) // 1024} KB")
