"""Rassemble les flux publics et écrit site/news.json. Aucune bibliothèque à installer.

Pour ajouter une source : une ligne de plus dans SOURCES.
(onglet, rubrique, nom affiché, adresse du flux, mots obligatoires ou None)
"""
import concurrent.futures as cf
import html, json, os, re, sys, unicodedata, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

RTS = "https://www.rts.ch/{}/?format=rss/news"
YT = "https://www.youtube.com/feeds/videos.xml?channel_id="
CLUBS = "real madrid|psg|paris saint-germain|aston villa|manzambi|nati|suisse|servette"

SOURCES = [
    ("infos", "Genève", "RTS Genève", RTS.format("info/regions/geneve"), None),
    ("infos", "Genève", "Tribune de Genève", "https://partner-feeds.publishing.tamedia.ch/rss/tdg/geneve", None),
    ("infos", "Suisse", "RTS Info", RTS.format("info/suisse"), None),
    ("infos", "Monde", "RTS Info", RTS.format("info/monde"), None),
    ("infos", "Monde", "France 24", "https://www.france24.com/fr/rss", None),
    ("infos", "Faits divers", "franceinfo", "https://www.franceinfo.fr/faits-divers.rss", None),
    ("sport", "Basket", "Basket USA", "https://www.basketusa.com/feed/", None),
    ("sport", "Basket", "TrashTalk", "https://trashtalk.co/feed/", None),
    ("sport", "Basket", "ACGBA", "https://acgba.ch/feed/", None),
    ("sport", "Basket", "Vidéo NBA", YT + "UCWJ2lWNubArHWmf3FIHbfcQ", None),
    ("sport", "Foot", "RTS Sport", RTS.format("sport/football"), None),
    ("sport", "Foot", "Foot Mercato", "https://www.footmercato.net/flux-rss", CLUBS),
    ("sport", "Foot", "RMC Sport", "https://rmcsport.bfmtv.com/rss/football/", CLUBS),
    ("sport", "Foot", "Servette FC", "https://www.servettefc.ch/feed/", None),
    ("sport", "Foot", "BBC Sport", "https://feeds.bbci.co.uk/sport/football/teams/aston-villa/rss.xml", None),
    ("sport", "Foot", "Vidéo Real Madrid", YT + "UCWV3obpZVGgJ3j9FVhEjF2Q", None),
    ("sport", "Foot", "Vidéo PSG", YT + "UCt9a_qP9CqHCNwilf-iULag", None),
    ("sport", "Foot", "Vidéo Aston Villa", YT + "UCICNP0mvtr0prFwGUQIABfQ", None),
    ("sport", "Cascades", "Vidéo Red Bull", YT + "UCblfuW_4rakIf2h6aqANefA", None),
    ("sport", "Cascades", "Vidéo Red Bull Bike", YT + "UCXqlds5f7B2OOs9vQuevl4A", None),
    ("sport", "Combat", "RMC Sport", "https://rmcsport.bfmtv.com/rss/sports-de-combat/", None),
    ("sport", "Combat", "La Sueur", "https://www.lasueur.com/feed", None),
    ("sport", "Combat", "Boxemag", "https://www.boxemag.com/feed/", None),
    ("sport", "Combat", "Vidéo UFC", YT + "UCvgfXK4nTYKudb0rFR6noLA", None),
    ("sport", "Combat", "Vidéo Judo", YT + "UCeYa3QaP2n7I8SpGSqD-kUQ", None),
    ("jeux", "", "Jeuxvideo.com", "https://www.jeuxvideo.com/rss/rss-news.xml", None),
    ("jeux", "", "Gamekult", "https://www.gamekult.com/feed.xml", None),
    ("cine", "", "AlloCiné", "https://www.allocine.fr/rss/news-cine.xml", None),
    ("reseaux", "Mes chaînes", "Vidéo GothamChess", YT + "UCQHX6ViZmPsWiYSFAyS0a3Q", None),
    ("reseaux", "Mes chaînes", "Vidéo Hikaru", YT + "UCweCc7bSMX5J4jEH7HFImng", None),
    ("reseaux", "Ça buzze", "Google Trends Suisse", "https://trends.google.com/trending/rss?geo=CH", None),
    ("reseaux", "Ça buzze", "Google Trends France", "https://trends.google.com/trending/rss?geo=FR", None),
]
PAR_SOURCE = 15
FAITS = re.compile(r"\b(police|accident|incendie|agress|braqu|cambriol|vol a|vols|meurtre|homicide|arret[ea]|interpell|disparu|collision|drame|tribunal|escroc|explosion|noyade|secours|pompiers|feu dans)", re.I)
CONSOLES = {"Nintendo": r"nintendo|switch|zelda|mario|pokemon", "Xbox": r"xbox|game pass", "PlayStation": r"playstation|ps ?[45]|ps plus"}


def plat(s):
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()


def propre(s):
    s = re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(s or "")))
    return re.sub(r"\s+", " ", s).strip()


def web(u):
    u = html.unescape((u or "").strip())
    return u.replace("http://", "https://", 1) if re.match(r"https?://[^\s\"'<>]+$", u) else ""


def date(s):
    s = (s or "").strip()
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def nom(e):
    return e.tag.rsplit("}", 1)[-1]


def lire(src):
    onglet, rub, source, url, mots = src
    req = urllib.request.Request(url, headers={"User-Agent": "J-News/1.0 (lecteur RSS personnel)"})
    with urllib.request.urlopen(req, timeout=25) as r:
        brut = r.read(6_000_000)
    if b"<!ENTITY" in brut:
        raise ValueError("flux refusé")
    now, out = datetime.now(timezone.utc), []
    for it in ET.fromstring(brut.strip()).iter():
        if nom(it) not in ("item", "entry"):
            continue
        titre = lien = quand = img = ""
        for e in it.iter():
            n = nom(e)
            if n == "title" and not titre:
                titre = propre(e.text)
            elif n == "link" and not lien:
                lien = web(e.text or e.get("href"))
            elif n in ("pubDate", "published", "updated", "date") and not quand:
                quand = e.text
            elif n == "picture" and not img:
                img = web(e.text)
            elif n in ("thumbnail", "content", "enclosure") and e.get("url") and not img:
                genre = (e.get("type") or "") + (e.get("medium") or "")
                if n == "thumbnail" or "image" in genre or re.search(r"\.(jpe?g|png|webp)", e.get("url"), re.I):
                    img = web(e.get("url"))
            elif n in ("description", "encoded") and e.text and not img:
                m = re.search(r"<img[^>]+src=[\"']([^\"']+)", html.unescape(e.text))
                img = web(m[1]) if m else ""
        if "s.w.org" in img:
            img = ""
        d = date(quand)
        if "Trends" in source:
            geo = url[-2:]
            lien = "https://trends.google.com/trending?geo=" + geo
        if not titre or not lien or not d or (mots and not re.search(r"\b(" + mots + r")\b", plat(titre))):
            continue
        age = now - d
        if age > timedelta(days=45 if source.startswith("Vidéo") or source in ("Servette FC", "ACGBA") else 10):
            continue
        rubs = [rub] if rub else []
        if onglet == "infos" and rub in ("Genève", "Suisse") and FAITS.search(plat(titre)):
            rubs.append("Faits divers")
        if onglet == "jeux":
            rubs = [c for c, m in CONSOLES.items() if re.search(m, plat(titre))]
        out.append(dict(o=onglet, r=rubs, t=titre[:180], s=source, l=lien, d=min(d, now).strftime("%Y-%m-%dT%H:%M:%SZ"), i=img))
    out.sort(key=lambda a: a["d"], reverse=True)
    return out[:PAR_SOURCE]


def anciens():
    """La version en ligne, pour garder les titres d'une source en panne."""
    u = os.environ.get("ADRESSE", "")
    if not u.startswith("https://"):
        return []
    try:
        with urllib.request.urlopen(u.rstrip("/") + "/news.json", timeout=20) as r:
            return json.load(r)["a"]
    except Exception:
        return []


def main():
    vieux, tout, pannes = anciens(), [], []
    with cf.ThreadPoolExecutor(8) as ex:
        for src, f in [(s, ex.submit(lire, s)) for s in SOURCES]:
            try:
                l = f.result()
            except Exception as e:
                l = [a for a in vieux if a["s"] == src[2] and a["o"] == src[0] and (not src[1] or src[1] in a["r"])]
                pannes.append(src[2])
                print("PANNE", src[2], src[1], type(e).__name__, e, file=sys.stderr)
            print(f"{len(l):3d}  {src[0]}/{src[1] or '-'}  {src[2]}")
            tout += l
    vus, res = set(), []
    for a in sorted(tout, key=lambda a: a["d"], reverse=True):
        cle = plat(a["t"])
        if cle in vus:
            continue
        vus.add(cle)
        res.append(a)
    if len(res) < 30:
        sys.exit("Trop peu de titres, la page en ligne reste comme elle est.")
    with open("site/news.json", "w", encoding="utf-8") as f:
        json.dump({"maj": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "pannes": pannes, "a": res}, f, ensure_ascii=False, separators=(",", ":"))
    print(len(res), "titres,", sum(bool(a["i"]) for a in res), "avec photo")


if __name__ == "__main__":
    main()
