"""Draws the notebook-style live cards (stats, languages, contribution graph).

Runs in GitHub Actions every day. Needs GH_TOKEN (the workflow's token works;
a personal token with read:user also counts private contributions).
"""
import base64, datetime as dt, io, json, os, sys, urllib.request
from fontTools import subset
from fontTools.ttLib import TTFont

USER = os.environ.get('GH_USER', 'higgsboson1710')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FD = os.path.join(ROOT, 'assets', 'fonts')
OUT = os.path.join(ROOT, 'assets')

FONTS = {'cv5': 'caveat-500.woff2', 'cv7': 'caveat-700.woff2', 'pm4': 'ibm-plex-mono-400.woff2'}
FAM = {'cv5': ("'Hand'", 500), 'cv7': ("'Hand'", 700), 'pm4': ("'Mono'", 400)}
INK, DARK, SOFT, RED, MUTE = '#26408b', '#1f2f6b', '#4a5a85', '#c2410c', '#6a7896'
PAPER, GRID, MARGIN, EDGE = '#fdfcf7', '#e2e9f2', '#f2a7a0', '#d9dee6'

Q = '''query($u:String!){user(login:$u){
 followers{totalCount}
 repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){totalCount}
 repositories(ownerAffiliations:OWNER,isFork:false,first:100){nodes{stargazerCount
   languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
 contributionsCollection{totalCommitContributions totalPullRequestContributions
   totalIssueContributions restrictedContributionsCount
   contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}'''


def fetch():
    req = urllib.request.Request('https://api.github.com/graphql',
                                 data=json.dumps({'query': Q, 'variables': {'u': USER}}).encode(),
                                 headers={'Authorization': f"bearer {os.environ['GH_TOKEN']}",
                                          'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(req))
    if 'errors' in d:
        sys.exit(json.dumps(d['errors']))
    return d['data']['user']


def esc(t):
    return str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


class Doc:
    def __init__(s, w, h):
        s.w, s.h, s.parts, s.used = w, h, [], {}

    def t(s, x, y, txt, f='cv5', size=26, fill=INK, anchor='start'):
        txt = str(txt)
        s.used[f] = s.used.get(f, '') + txt
        fam, wt = FAM[f]
        s.parts.append(f'<text x="{x}" y="{y}" font-family="{fam}, cursive" font-weight="{wt}" '
                       f'font-size="{size}" fill="{fill}" text-anchor="{anchor}">{esc(txt)}</text>')

    def raw(s, p):
        s.parts.append(p)

    def font(s, k, text):
        ft = TTFont(os.path.join(FD, FONTS[k]))
        o = subset.Options(); o.flavor = 'woff2'; o.layout_features = ['*']
        sb = subset.Subsetter(o); sb.populate(text=text + ' '); sb.subset(ft)
        b = io.BytesIO(); ft.flavor = 'woff2'; ft.save(b)
        return base64.b64encode(b.getvalue()).decode()

    def save(s, name, title):
        css = ''.join(f"@font-face{{font-family:{FAM[k][0]};font-weight:{FAM[k][1]};"
                      f"src:url(data:font/woff2;base64,{s.font(k, v)}) format('woff2');}}"
                      for k, v in s.used.items())
        w, h = s.w, s.h
        bg = (f'<defs><pattern id="g" width="24" height="24" patternUnits="userSpaceOnUse">'
              f'<path d="M24 0H0V24" fill="none" stroke="{GRID}"/></pattern></defs>'
              f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="4" fill="{PAPER}"/>'
              f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="4" fill="url(#g)"/>'
              f'<path d="M60 1V{h-1}" stroke="{MARGIN}" stroke-width="2"/>'
              f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="4" fill="none" stroke="{EDGE}"/>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
               f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title><style>{css}</style>'
               f'{bg}{"".join(s.parts)}</svg>')
        open(os.path.join(OUT, name), 'w').write(svg)


W, L = 880, 88


def stats_card(u):
    cc = u['contributionsCollection']
    stars = sum(r['stargazerCount'] for r in u['repositories']['nodes'])
    cells = [(cc['totalCommitContributions'] + cc['restrictedContributionsCount'], 'commits'),
             (cc['totalPullRequestContributions'], 'pull requests'),
             (cc['totalIssueContributions'], 'issues'),
             (u['repositoriesContributedTo']['totalCount'], 'repos touched'),
             (stars, 'stars'),
             (u['followers']['totalCount'], 'followers')]
    d = Doc(W, 200)
    d.t(L, 46, 'fig. 2 · activity, counted (commits: this year)', 'cv5', 26, RED)
    cw = (W - L - 40) / len(cells)
    for i, (n, lab) in enumerate(cells):
        x = L + i * cw
        d.t(x, 122, n, 'cv7', 58, DARK if i else RED)
        d.raw(f'<path d="M{x} 136 C {x+30} 133, {x+70} 138, {x+cw-28} 134" fill="none" '
              f'stroke="{INK}" stroke-width="1.4" opacity=".45" stroke-linecap="round"/>')
        d.t(x, 164, lab, 'cv5', 22, SOFT)
    d.save('live-stats.svg', 'GitHub activity: ' + ', '.join(f'{n} {l}' for n, l in cells))


PALETTE = [INK, RED, '#2f7d4f', '#b7791f', '#7b4fa0', MUTE]


def langs_card(u):
    tot = {}
    for r in u['repositories']['nodes']:
        for e in r['languages']['edges']:
            tot[e['node']['name']] = tot.get(e['node']['name'], 0) + e['size']
    top = sorted(tot.items(), key=lambda kv: -kv[1])
    if len(top) > 6:
        top = top[:5] + [('other', sum(v for _, v in top[5:]))]
    s = sum(v for _, v in top) or 1
    d = Doc(W, 210)
    d.t(L, 46, 'fig. 3 · languages, by bytes written', 'cv5', 26, RED)
    x0, bw, y = L, W - L - 48, 74
    x = x0
    for i, (name, v) in enumerate(top):
        w = bw * v / s
        c = PALETTE[i % len(PALETTE)]
        d.raw(f'<path d="M{x+1} {y+2} L{x+w-1} {y} L{x+w} {y+26} L{x} {y+27} Z" fill="{c}" opacity=".8"/>')
        x += w
    d.raw(f'<path d="M{x0-2} {y-3} L{x0+bw+2} {y-4} L{x0+bw+3} {y+30} L{x0-3} {y+31} Z" fill="none" '
          f'stroke="{DARK}" stroke-width="1.6" stroke-linejoin="round"/>')
    cols = 3
    for i, (name, v) in enumerate(top):
        cx, cy = L + (i % cols) * 250, 146 + (i // cols) * 34
        c = PALETTE[i % len(PALETTE)]
        d.raw(f'<rect x="{cx}" y="{cy-15}" width="16" height="16" fill="{c}" opacity=".8"/>')
        d.t(cx + 26, cy, name, 'cv7', 25, DARK)
        d.t(cx + 200, cy, f'{100*v/s:.0f}%', 'pm4', 13, MUTE, 'end')
    d.save('live-langs.svg', 'Top languages: ' + ', '.join(f'{n} {100*v/s:.0f}%' for n, v in top))


def calendar_card(u):
    cal = u['contributionsCollection']['contributionCalendar']
    weeks = cal['weeks'][-53:]
    mx = max([dd['contributionCount'] for wk in weeks for dd in wk['contributionDays']] + [1])
    cell, gap = 11, 2.4
    gx, gy = L + 28, 92
    h = gy + 7 * (cell + gap) + 64
    d = Doc(W, int(h))
    d.t(L, 46, 'fig. 4 · contribution graph, last 12 months', 'cv5', 26, RED)
    d.t(W - 40, 46, f"{cal['totalContributions']} contributions", 'cv7', 26, DARK, 'end')
    last_m = None
    red_done = False
    for wi, wk in enumerate(weeks):
        x = gx + wi * (cell + gap)
        for dd in wk['contributionDays']:
            day = dt.date.fromisoformat(dd['date'])
            y = gy + ((day.weekday() + 1) % 7) * (cell + gap)
            n = dd['contributionCount']
            if day.day <= 7 and day.weekday() == 6 and day.month != last_m:
                last_m = day.month
                d.t(x, gy - 12, day.strftime('%b').lower(), 'pm4', 11, MUTE)
            if n == 0:
                d.raw(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="none" stroke="#c9d3e3" stroke-width="1"/>')
            else:
                lv = 0.25 + 0.75 * min(1, (n / mx) ** 0.6)
                col = RED if (n == mx and not red_done) else INK
                red_done = red_done or n == mx
                d.raw(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="{col}" opacity="{lv:.2f}"/>')
    for i, lab in ((1, 'mon'), (3, 'wed'), (5, 'fri')):
        d.t(gx - 8, gy + i * (cell + gap) + 10, lab, 'pm4', 10, MUTE, 'end')
    d.t(gx, h - 22, 'darker ink = busier day; the red square is the busiest one', 'cv5', 22, SOFT)
    d.save('live-calendar.svg', f"Contribution graph: {cal['totalContributions']} contributions in the last year")


if __name__ == '__main__':
    u = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else fetch()
    stats_card(u); langs_card(u); calendar_card(u)
    print('cards written')
