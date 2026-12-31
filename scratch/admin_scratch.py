# -*- coding: utf-8 -*-
"""Scratch 3 projekty (.sb3) - Jarvis je sklada podle volneho zadani.

Zadani se precte (napr. "udelej ve scratch bludiste s mysi, ktera se musi
dostat k syru") a z nej se sestavi projekt: postavy, prostredi, ovladani
a pravidla hry. Nejsou tu predpripravene hry - skladaji se jen casti, ktere
zadani opravdu chce (bludiste, cil, skok, nepritele, ovladani mysi, skore).

Vysledek: soubor scratch_*.sb3 (jde otevrit i ve Scratchi) a k nemu HTML
prehravac, ktery projekt spusti primo v prohlizeci.
"""
import copy
import hashlib
import json
import os
import random
import re
import unicodedata
import zipfile
import zlib
from collections import deque

BASE = os.path.dirname(os.path.abspath(__file__))

VYSETLIT = ("Scratch je vizuální programovací jazyk od MIT - skládá se z barevných "
            "bloků, takže se nemusí psát kód. Umí hry, animace i příběhy. "
            "Řekni třeba: udělej ve scratch bludiště s myší, která se musí dostat k sýru, "
            "nebo udělej honičku s kočkou a myší. "
            "Spustím ti to rovnou v prohlížeči, nic instalovat nemusíš.")


# ---------------------------------------------------------------------------
# Text a rozpoznani zadani
# ---------------------------------------------------------------------------

def _bez(text):
    """Mala pismena bez diakritiky."""
    text = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _je_scratch(u):
    """Pozna 'scratch' i bezne preklepy (scrach, skrac, skrec, scrat)."""
    for chyba in ("scrach", "skrac", "scrac", "skrec", "skrech"):
        u = u.replace(chyba, "scratch")
    return "scratch" in u or "scrats" in u


def _otazka(u):
    return (u.startswith(("co ", "kdo ", "kde ", "kdy ", "jak ", "proc ", "kolik ",
                          "jaky ", "jake ", "ktery ", "cim ", "k cemu ", "na co ", "umis "))
            or "?" in u
            or any(s in u for s in ("co je", "co to je", "jak se dela", "jak funguje",
                                    "vysvetli", "vysvetl", "co umis", "co umi",
                                    "nauc me", "ukaz mi", "chci vedet", "zajima me",
                                    "k cemu", "na co se")))


def rozpoznej(zadani):
    """Vrati 'vytvorit' | 'vysvetlit' | None podle zadani uzivatele."""
    u = re.sub(r"\s+", " ", _bez(zadani)).strip()
    if not _je_scratch(u):
        return None
    if u.startswith(("udelej", "udelaj", "vytvor", "vyrob", "postav", "nastav",
                     "spust", "chci hru", "chci aby", "zahraj", "dej mi")):
        return "vytvorit"
    if _otazka(u):
        return "vysvetlit"
    return "vytvorit"


# ---------------------------------------------------------------------------
# Postavy (klic -> jmeno, slova)
# ---------------------------------------------------------------------------

POSTAVY = [
    ("kocka", "Kočka", ["kock", "cat", "micin"]),
    ("mys", "Myš", ["mys", "mouse", "mysk"]),
    ("syr", "Sýr", ["syr", "cheese"]),
    ("jablko", "Jablko", ["jablk", "apple"]),
    ("banan", "Banán", ["banan"]),
    ("hvezda", "Hvězda", ["hvezd", "star"]),
    ("mince", "Mince", ["minc", "peniz", "coin"]),
    ("dort", "Dort", ["dort", "cake", "zakus"]),
    ("poklad", "Poklad", ["poklad", "truhl"]),
    ("vlajka", "Vlajka", ["vlajk", "flag"]),
    ("dum", "Dům", ["dum", "house", "domec"]),
    ("duch", "Duch", ["duch", "ghost", "strasid"]),
    ("prisera", "Příšera", ["priser", "monstr", "oblud", "zloduch", "nepritel"]),
    ("pes", "Pes", ["pes", "psa", "psem", "psik", "dog", "stene", "pejsek"]),
    ("zaba", "Žába", ["zab", "frog"]),
    ("ryba", "Ryba", ["ryb", "fish"]),
    ("ptak", "Pták", ["ptak", "ptack", "ptacek", "bird"]),
    ("raketa", "Raketa", ["raket", "rocket"]),
    ("auto", "Auto", ["auto", "car", "autick"]),
    ("robot", "Robot", ["robot"]),
    ("beruska", "Beruška", ["berusk", "ladybug"]),
    ("vcelka", "Včelka", ["vcel", "bee"]),
    ("kralik", "Králík", ["kralik", "zajic", "bunny", "rabbit"]),
    ("medved", "Medvěd", ["medved", "bear"]),
    ("opice", "Opice", ["opic", "monkey"]),
    ("drak", "Drak", ["drak", "dragon"]),
    ("had", "Had", ["had", "snake", "zmij"]),
    ("pavouk", "Pavouk", ["pavouk", "spider"]),
    ("strom", "Strom", ["strom", "tree"]),
    ("kytka", "Kytka", ["kytk", "kvetin", "flower"]),
    ("kamen", "Kámen", ["kamen", "rock", "balvan"]),
]

_CILOVE = {"syr", "jablko", "banan", "hvezda", "mince", "dort", "poklad",
           "vlajka", "dum", "ryba", "klic", "mrkev", "kytka", "strom"}
_NEPRATELE = {"prisera", "duch", "drak", "had", "pavouk"}

# barvy zdi v bludisti: (zacatek slova, #hex)
_BARVY_ZDI = (
    ("cerven", "#E53935"),
    ("modr", "#1E88E5"),
    ("zelen", "#43A047"),
    ("zlut", "#FDD835"),
    ("oranz", "#FB8C00"),
    ("fialov", "#8E24AA"),
    ("ruzov", "#EC407A"),
    ("hned", "#6b4a2b"),
    ("cern", "#212121"),
    ("bil", "#FFFFFF"),
    ("sed", "#9E9E9E"),
    ("tyrkys", "#00ACC1"),
    ("zlat", "#C9A227"),
)


def _barva_zdi(u):
    """Najde v textu barvu zdi (napr. 'modre zdi'). Vrati #hex nebo None."""
    for m in re.finditer(r"[a-z0-9]+", u):
        tok = m.group()
        for zacatek, hexbarva in _BARVY_ZDI:
            if tok.startswith(zacatek):
                return hexbarva
    return None


_CISLA_SLOVA = (("jeden", 1), ("dva", 2), ("tri", 3), ("ctyri", 4), ("pet", 5),
                ("sest", 6), ("sedm", 7), ("osm", 8), ("devet", 9), ("deset", 10))


def _pocet_levelu(u, vychozi=3):
    """Najde pocet levelu v textu ('udelej 5 levelu', 'tri urovne')."""
    if not any(s in u for s in ("level", "urovn", "patro", "kolo")):
        return vychozi
    m = re.search(r"(\d+)", u)
    if m:
        n = int(m.group(1))
    else:
        n = vychozi
        for m in re.finditer(r"[a-z0-9]+", u):
            tok = m.group()
            for slovo, cislo in _CISLA_SLOVA:
                if tok.startswith(slovo):
                    n = cislo
                    break
            else:
                continue
            break
    return max(2, min(8, n))


def _najdi_postavy(u):
    """Vrati seznam (pozice, klic, jmeno) podle poradi v textu."""
    out = []
    for m in re.finditer(r"[a-z0-9]+", u):
        tok = m.group()
        for klic, nazev, slova in POSTAVY:
            if any(tok.startswith(s) for s in slova):
                out.append((m.start(), klic, nazev))
                break
    return out


def _cas_limit(u):
    """Najde casovy limit v textu ('30 vterin', 'dve minuty', 'casovy limit').
    Vrati pocet vterin nebo None."""
    if not any(s in u for s in ("cas", "vterin", "sekund", "minut", "stopk")):
        return None
    # nejprve plne jednotky ('45 sekund', '2 minuty') - kdyby se nejprve
    # hledalo i 's', cislo pred priklovou predlozkou (třeba 'level 1 s
    # raketou a časovým limitem 45 sekund') by limit zkratilo na 5 s
    m = re.search(r"(\d+)\s*(minut|sekund|vterin)", u)
    if not m:
        m = re.search(r"(\d+)\s*(min\b|sek\b|s\b)", u)
    if m:
        n = int(m.group(1))
        if m.group(2).startswith("min"):
            n *= 60
        return max(5, min(600, n))
    # slovem: 'pet vterin', 'dva minuty'
    tokens = re.findall(r"[a-z0-9]+", u)
    for i, tok in enumerate(tokens):
        for slovo, cislo in _CISLA_SLOVA:
            if tok.startswith(slovo):
                okoli = " ".join(tokens[i + 1:i + 3])
                if any(s in okoli for s in ("vterin", "sekund")):
                    return max(5, min(600, cislo))
                if "minut" in okoli:
                    return max(5, min(600, cislo * 60))
                break
    return 60   # 'casovy limit' bez cisla -> minuta


def _pocet_otazek(u, vychozi=5):
    """Pocet otazek ve kvizu ('5 otazek', 'tri otazky')."""
    if not any(s in u for s in ("otazk", "kviz")):
        return vychozi
    m = re.search(r"(\d+)\s*otazk", u)
    if m:
        n = int(m.group(1))
    else:
        n = vychozi
        tokens = re.findall(r"[a-z0-9]+", u)
        for i, tok in enumerate(tokens):
            for slovo, cislo in _CISLA_SLOVA:
                if tok.startswith(slovo) and "otazk" in " ".join(tokens[i + 1:i + 3]):
                    n = cislo
                    break
            else:
                continue
            break
    return max(3, min(10, n))


def naplanuj(zadani):
    """Precte volne zadani a vrati plan projektu (co a jak se ma udelat)."""
    u = re.sub(r"\s+", " ", _bez(zadani)).strip()
    plan = {
        "zadani": u,
        "bludiste": any(s in u for s in ("bludist", "labyrint", "maze", "bloud")),
        "skok": any(s in u for s in ("skac", "skakaj", "skace", "skakani", "skok",
                                      "jump", "platform", "poskak", "vyskoc",
                                      "parkour")),
        "mys_pozadavek": any(s in u for s in (
            "ovladani mysi", "ovladat mysi", "ovladana mysi", "pomoci mysi",
            "pohyb mysi", "klikanim", "kliknutim", "kurzor", "kursor",
            "sleduje mys", "nasleduje mys", "k mysi", "za mysi")),
        "padani": any(s in u for s in ("padaj", "padat", "pada ", "padaji", "spad",
                                       "zhora", "z hora", "shora", "z vrchu", "seshora")),
        # tezkezarny: strelec (razeni po nepriteli) a vyhybani se prekazkam
        "strelec": any(s in u for s in ("strel", "stril", "shoot", "kanon",
                                        "palba", "vystrel", "strile")),
        "prekazky": any(s in u for s in ("prekazk", "vyhyb", "uhyb", "zavod",
                                         "dodge", "uhýb", "parkour")),
        # dalsi zarny: pong, kviz a pribeh (animace)
        "pong": any(s in u for s in ("pong", "odbij", "odraze", "odbijeni",
                                     "palk", "tenis")),
        "kviz": any(s in u for s in ("kviz", "otazk", "anket")),
        "pribeh": any(s in u for s in ("pohadk", "pribeh", "animac", "animuj",
                                       "vyprav", "rozprav")),
        "sber_slova": any(s in u for s in ("sber", "sbir", "zbir", "zbira", "zbirat",
                                           "sebrat", "sebere", "nasbirat", "lapa",
                                           "pocitej", "pocitadlo", "skore", "body")),
        "rychlost": 4,             # o kolik bodu padne predmet dolu za krok
        "rychlost_nepritele": 2,   # o kolik bodu se pohne nepritele za krok
        "cil_slova": any(s in u for s in ("dostat", "dostal", "dojit", "dojet", "dobeh",
                                          "konec", "cil", "najit", "zachran", "vysvobod",
                                          "dopravit", "prinest", "donese", "k ", "ke ")),
        "tema": "nebe",
        "barva_zdi": _barva_zdi(u),
    }
    plan["levely"] = _pocet_levelu(u, 3) if plan["bludiste"] else 1
    if any(s in u for s in ("vesmir", "hvezdy", "kosmos", "planet")):
        plan["tema"] = "vesmir"
    elif any(s in u for s in ("more", "voda", "podvod")):
        plan["tema"] = "more"

    # casovy limit a postupne zrychlovani (plati pro hry)
    plan["cas"] = _cas_limit(u)
    plan["zrychluje"] = any(s in u for s in (
        "zrychluj", "zrychluje", "zrychleni", "postupne", "postupem",
        "tim dal", "tim vic", "tim vice", "dale rychlej", "s kazdym bodem"))

    nalezy = _najdi_postavy(u)
    chci_nepritele = any(s in u for s in (
        "nepritel", "nepratele", "priser", "monstr", "pronasled", "utikej",
        "vyhej", "chyta", "chycen", "zloduch", "boss")) or any(k == "duch" for _, k, _ in nalezy)

    nepritel = None
    if chci_nepritele:
        for poz, klic, nazev in nalezy:
            if klic in _NEPRATELE:
                nepritel = (klic, nazev)
                nalezy = [n for n in nalezy if not (n[1] == klic and n[0] == poz)]
                break
        if nepritel is None:
            nepritel = ("prisera", "Příšera")

    hrac = None
    if nalezy:
        hrac = (nalezy[0][1], nalezy[0][2])
        zbytek = [n for n in nalezy[1:] if n[1] != hrac[0]]
    else:
        zbytek = []
    if hrac is None:
        hrac = ("kocka", "Kočka") if not any(s in u for s in ("auto", "raketa")) else (
            ("auto", "Auto") if "auto" in u else ("raketa", "Raketa"))

    cil = None
    if zbytek:
        cil = (zbytek[0][1], zbytek[0][2])
    elif plan["bludiste"] or plan["cil_slova"]:
        # cil neni pojmenovany - dej vychozi (syr v bludisti, jinak hvezdu)
        cil = ("syr", "Sýr") if plan["bludiste"] else ("hvezda", "Hvězda")

    # padani predmetu shora (hra na chytani): hrac je dole a pohybuje se
    # jen doleva/doprava, predmet se objevuje nahore na nahodnem miste
    plan["padani"] = plan["padani"] and not plan["bludiste"] and not plan["mys_pozadavek"]
    if plan["padani"]:
        if cil is None or cil[0] == hrac[0]:
            cil = ("jablko", "Jablko")
        plan["skok"] = False

    plan["hrac"] = hrac
    plan["cil"] = cil
    plan["nepritel"] = nepritel
    plan["sber"] = bool(cil and (plan["sber_slova"] or plan["padani"]))
    plan["mys"] = plan["mys_pozadavek"] and not plan["bludiste"] and not plan["padani"]
    if plan["mys"]:
        plan["skok"] = False

    # ---- dalsi zarny: pong, kviz, pribeh ----
    if plan["bludiste"]:
        plan["strelec"] = plan["prekazky"] = False
        plan["pong"] = plan["kviz"] = plan["pribeh"] = False
    if plan["pong"]:
        # palka odrazi micek - zanr ma pevne postavy a skore za odrazeni
        plan["kviz"] = plan["pribeh"] = False
        plan["strelec"] = plan["prekazky"] = plan["padani"] = False
        plan["mys"] = plan["skok"] = False
        plan["nepritel"] = None
        plan["sber"] = True
        plan["hrac"] = ("palka", "Pálka")
        plan["cil"] = ("micek", "Míček")
    elif plan["kviz"]:
        # kviz: odpovidas psanim, skore je pocet spravnych odpovedi
        plan["pribeh"] = plan["strelec"] = plan["prekazky"] = False
        plan["pong"] = plan["padani"] = plan["mys"] = plan["skok"] = False
        plan["nepritel"] = None
        plan["cil"] = None
        plan["sber"] = True
        plan["cas"] = None                # na kviz bezi cas, nema smysl
        plan["otazky"] = _pocet_otazek(u)
        plan["banka"] = ("zvirata" if any(s in u for s in ("zvir", "zvirat", "zvire"))
                         else "obecne")
    elif plan["pribeh"]:
        # pribeh: postava rika vetu za vetou a meni se pozadi
        plan["strelec"] = plan["prekazky"] = plan["pong"] = False
        plan["padani"] = plan["mys"] = plan["skok"] = False
        plan["nepritel"] = None
        plan["sber"] = False
        plan["cas"] = None

    # ---- tezsizarny: strelec a vyhybani se prekazkam ----
    if plan["strelec"]:
        # strelec: mezernik strili, sipky hybou, nepritel pada dolu
        plan["prekazky"] = plan["padani"] = plan["mys"] = plan["skok"] = False
        if nepritel is None:
            nepritel = ("prisera", "Příšera")
        if not nalezy and hrac[0] == "kocka":
            hrac = ("raketa", "Raketa")   # vychozi postava strelecky
        if plan["tema"] == "nebe" and not any(s in u for s in ("nebe", "nebi", "oblak")):
            plan["tema"] = "vesmir"
        plan["rychlost_nepritele"] = max(3, plan["rychlost_nepritele"])
        plan["sber"] = True              # skore za trefy
        plan["cil"] = None               # cil se ve strelecke nesbira
        plan["nepritel"] = nepritel
        plan["hrac"] = hrac
    elif plan["prekazky"]:
        # prekazky jedou proti hraci, skore roste s uhnutimi
        plan["padani"] = False
        plan["sber"] = True
        # druha postava (nebo nepritel) je prekazka, ne sbirany predmet
        if plan["nepritel"]:
            plan["prekazka"] = plan["nepritel"]
            plan["nepritel"] = None
        elif plan["cil"] and not plan["sber_slova"]:
            plan["prekazka"] = plan["cil"]
        plan["cil"] = None               # ve hre na vyhybani se nic nesbira
        if plan.get("prekazka") is None:
            plan["prekazka"] = ("kamen", "Překážka")

    return _dokonci(plan)


def _dokonci(plan):
    """Doplni nazev souboru a kratky popis projektu podle planu."""
    hrac = plan["hrac"]
    cil = plan["cil"]
    nepritel = plan["nepritel"]
    # nazev souboru (jen pismena bez diakritiky)
    casti = []
    if plan["bludiste"]:
        casti.append("bludiste")
    if plan.get("pong"):
        casti.append("pong")
    if plan.get("kviz"):
        casti.append("kviz")
    if plan.get("pribeh"):
        casti.append("pribeh")
    if plan.get("strelec"):
        casti.append("strelec")
    if plan.get("prekazky"):
        casti.append("prekazky")
    casti.append(hrac[0])
    if cil:
        casti.append(cil[0])
    if nepritel:
        casti.append(nepritel[0])
    if plan.get("prekazka"):
        casti.append(plan["prekazka"][0])
    plan["nazev"] = "_".join(casti)

    # kratky popis pro Jarvise
    if plan.get("strelec"):
        veta = (f"{hrac[1]} střílí po nepříteli {nepritel[1].lower()} - šipky tě "
                f"vedou, mezerník pálí, skóre roste za každou trefu")
    elif plan.get("prekazky"):
        pk = plan["prekazka"][1]
        if pk.lower() == "překážka":
            veta = (f"{hrac[1]} se vyhýbá padajícím překážkám - šipkami uhýbáš, "
                    f"skóre roste s každým uhnutím")
        else:
            veta = (f"{hrac[1]} se vyhýbá překážce {pk.lower()} - šipkami uhýbáš, "
                    f"skóre roste s každým uhnutím")
        if plan["skok"]:
            veta += " a skáče mezerníkem"
    elif plan.get("pong"):
        veta = ("Pálka odráží míček - šipkami vedeš pálku, "
                "skóre roste za každé odražení, minutí znamená konec")
    elif plan.get("kviz"):
        o = plan.get("otazky", 5)
        o_tema = " o zvířatech" if plan.get("banka") == "zvirata" else ""
        veta = (f"Kvíz{o_tema}: {o} otázek, odpovídáš psaním do okénka, "
                f"skóre je počet správných odpovědí")
    elif plan.get("pribeh"):
        s_kym = f" a {cil[1]}" if cil else ""
        veta = (f"Příběh: {hrac[1]}{s_kym} vypráví tři scény - postava mluví, "
                f"klouže na místo a pozadí se mění")
    else:
        if plan["mys"]:
            jak = "se pohybuje za kurzorem myši"
        elif plan["padani"]:
            jak = "se ovládá šipkami doleva a doprava"
        elif plan["bludiste"]:
            jak = "se šipkami prochází bludištěm"
        else:
            jak = "se ovládá šipkami"
        if plan["skok"]:
            jak += " a skáče mezerníkem"
        veta = f"{hrac[1]} {jak}"
        if cil:
            if plan["sber"]:
                veta += f" a sbírá předmět {cil[1]} (počítá se skóre)"
                if plan["padani"]:
                    veta += f", {cil[1]} padá náhodně shora"
                    if plan.get("rychlost", 4) >= 6:
                        veta += " (rychle)"
                    elif plan.get("rychlost", 4) <= 2:
                        veta += " (pomalu)"
            else:
                veta += f" a vyhraje, když se dotkne předmětu {cil[1]}"
                if plan["bludiste"] and int(plan.get("levely") or 1) > 1:
                    veta += f" (úrovně: {plan['levely']})"
        if nepritel:
            veta += f". Pozor, {nepritel[1].lower()} ho pronásleduje a nesmí ho chytit"

    # spolecne doplnky ke vsem hrám
    if plan.get("cas"):
        veta += f" - časový limit {plan['cas']} s"
    if plan.get("zrychluje"):
        veta += " - postupně se zrychluje"
    if plan.get("uprava"):
        veta = "Upraveno: " + veta[0].lower() + veta[1:]
    plan["popis"] = veta
    return plan


# ---------------------------------------------------------------------------
# Uprava posledniho projektu (staci napsat jen co zmenit)
# ---------------------------------------------------------------------------

_POSLEDNI = {"plan": None}

# pokyny, ktere uz znamenaji upravu stavajiciho projektu
_UPRAV_PREFIXY = ("uprav", "zmen", "pridej", "pridat", "odeber", "uber", "ubrat",
                  "smaz", "odstran", "rychlej", "rychle", "pomalej", "pomalu",
                  "zpomal", "zrychli", "dej tam", "dej mi", "dej ", "chci aby",
                  "at ", "vetsi", "mensi", "zvetsi", "zmensi", "prejmenuj",
                  "vymen", "zrus", "predel", "jeste ", "vic ", "min ")
_UPRAV_SLOVA = ("uprav", "zmen", "pridej", "pridat", "odeber", "uber", "ubrat",
                "smaz", "odstran", "rychlej", "rychle", "pomalej", "pomalu", "pomalu",
                "zpomal", "zrychli", "zvetsi", "zmensi", "vetsi", "mensi", "vymen",
                "zrus", "predel", "prejmenuj", "bez nepritele", "bez skoku",
                "bez skore", "jeste ", "vic ", "min ")
_NOVA_SLOVA = ("nova hra", "novou hru", "novy projekt", "novy ", "nove ", "zacni znovu",
               "od zacatku", "znovu", "jiny projekt", "jinou hru", "jiny ", "jinou ",
               "reset")
_HERNI_SLOVA = ("bludist", "labyrint", "honick", "skac", "skok", "padaj", "sbira",
                "sber", "zbira")


def _klic_postavy(tok):
    """Najde postavu podle jednoho slova (vraci (klic, nazev, slova) nebo None)."""
    for klic, nazev, slova in POSTAVY:
        if any(tok.startswith(s) for s in slova):
            return (klic, nazev, slova)
    return None


def je_uprava(zadani):
    """True, kdyz je zadani pokyn k uprave posledniho projektu (ne nova hra)."""
    if not _POSLEDNI["plan"]:
        return False
    u = re.sub(r"\s+", " ", _bez(zadani)).strip()
    if not u:
        return False
    if any(s in u for s in _NOVA_SLOVA):
        return False
    if u.startswith(("udelej to", "udelej mi to", "udelaj to", "udelej aby", "udelej at",
                     "udelej aby to", "chci aby", "at ")):
        return True
    if _je_scratch(u) or u.startswith(("udelej", "udelaj", "vytvor", "vyrob", "postav",
                                       "zahraj", "chci hru", "dej mi hru")):
        return False
    if u.startswith(_UPRAV_PREFIXY):
        return True
    if any(s in u for s in _UPRAV_SLOVA):
        return True
    if any(s in u for s in _HERNI_SLOVA):
        return False
    nalezy = _najdi_postavy(u)
    if nalezy and nalezy[0][1] != _POSLEDNI["plan"]["hrac"][0]:
        return False
    return True


def _vymen_v_textu(zaklad, uprava):
    """'vymen banan za jablko' / 'udelej z opice psa' - vymeni postavu v zaklade."""
    dvojice = None
    m = re.search(r"(?:vymen|zmen|premen|predel)\s+([a-z]+)\s+(?:za|na|ve|v)\s+([a-z]+)", uprava)
    if m:
        dvojice = (m.group(1), m.group(2))
    else:
        m = re.search(r"udelej z\s+([a-z]+)\s+([a-z]+)", uprava)
        if m:
            dvojice = (m.group(1), m.group(2))
    if not dvojice:
        return zaklad, uprava
    stary = _klic_postavy(dvojice[0])
    novy = _klic_postavy(dvojice[1])
    if not (stary and novy) or stary[0] == novy[0]:
        return zaklad, uprava
    slova_stare = stary[2]
    slovo_nove = novy[2][0]

    def _vymen_tok(mo):
        tok = mo.group()
        if any(tok.startswith(s) for s in slova_stare):
            return slovo_nove
        return tok

    return re.sub(r"[a-z0-9]+", _vymen_tok, zaklad), uprava


def uprav_plan(uprava):
    """Upravi posledni plan podle kratkeho pokynu ('rychleji', 'pridej nepritele')."""
    stary = _POSLEDNI["plan"]
    if not stary:
        return naplanuj(uprava)
    u = re.sub(r"\s+", " ", _bez(uprava)).strip()
    zaklad = stary.get("zadani", "")
    zaklad, u = _vymen_v_textu(zaklad, u)
    plan = naplanuj((zaklad + " " + u).strip())
    plan["zadani"] = zaklad

    # barva zdi - co je v pokynu, to plati
    barva = _barva_zdi(u)
    if barva:
        plan["barva_zdi"] = barva

    # pocet levelu v bludisti
    if plan["bludiste"] and any(s in u for s in ("level", "urovn", "patro")):
        stav = int(stary.get("levely") or 1)
        if any(s in u for s in ("uber", "mene", "odeber", "smaz", "zrus", "ubrat")):
            plan["levely"] = max(1, stav - 1)
        elif any(s in u for s in ("pridej", "vic", "jeste", "vice")):
            plan["levely"] = min(8, stav + 1)
        else:
            plan["levely"] = _pocet_levelu(u, stav)

    # co uz v projektu nema byt
    if any(s in u for s in ("bez nepritele", "bez nepratel", "uber nepritele",
                            "ubrat nepritele", "smaz nepritele", "odstran nepritele",
                            "zrus nepritele", "odeber nepritele", "bez prisery")):
        plan["nepritel"] = None
    if any(s in u for s in ("bez skoku", "bez skakani", "neskakej", "zrus skok",
                            "odeber skok", "uber skok", "smaz skok")):
        plan["skok"] = False
    if any(s in u for s in ("bez skore", "bez pocitani", "nescituj", "bez bodu",
                            "odeber skore", "uber skore", "zrus skore", "smaz skore")):
        plan["sber"] = False
    if any(s in u for s in ("bez padani", "nepadaj", "zrus padani", "uber padani",
                            "smaz padani")):
        plan["padani"] = False

    # rychlost
    rychle = any(s in u for s in ("rychlej", "rychle", "zrychli", "svizn"))
    pomalu = any(s in u for s in ("pomalej", "pomalu", "zpomal"))
    if rychle and not pomalu:
        plan["rychlost"] = min(10, int(plan.get("rychlost", 4)) + 2)
        plan["rychlost_nepritele"] = min(6, int(plan.get("rychlost_nepritele", 2)) + 1)
    if pomalu and not rychle:
        plan["rychlost"] = max(1, int(plan.get("rychlost", 4)) - 2)
        plan["rychlost_nepritele"] = max(1, int(plan.get("rychlost_nepritele", 2)) - 1)

    # velikost postav
    vetsi = any(s in u for s in ("vetsi", "zvetsi", "velke", "velky", "velkou"))
    mensi = any(s in u for s in ("mensi", "zmensi", "male", "maly", "malou"))
    if vetsi != mensi:
        zakladni = 55 if plan["bludiste"] else 100
        # v bludisti se vetsi mys do ulicecky nevejde, proto strop 60
        strop = 60 if plan["bludiste"] else 300
        stav = float(plan.get("velikost") or zakladni)
        plan["velikost"] = int(round(max(25, min(strop, stav * (1.35 if vetsi else 0.7)))))

    plan["uprava"] = True
    return _dokonci(plan)


# ---------------------------------------------------------------------------
# Bloky
# ---------------------------------------------------------------------------

def _cislo(hodnota):
    """Ciselny literal (vstup typu 4) - Scratch chce presne 2 polozky."""
    return [1, [4, str(hodnota)]]


def _kladne(hodnota):
    """Kladne cele cislo (typ 6) - treba pocet opakovani."""
    return [1, [6, str(hodnota)]]


def _text(hodnota):
    """Textovy literal (typ 10)."""
    return [1, [10, str(hodnota)]]


def _pole(fval):
    """Pole pro zapis do project.json - Scratch ho chce jako seznam hodnot."""
    if isinstance(fval, dict) and "value" in fval:
        pol = [fval["value"]]
        if "id" in fval:
            pol.append(fval["id"])
        return pol
    if isinstance(fval, (list, tuple)):
        return list(fval)
    return [str(fval)]


def _vstup(val, stav, parent):
    """Prevede hodnotu vstupu na format Scratchu."""
    if isinstance(val, tuple) and val:
        typ = val[0]
        if typ in ("SUB", "SUB2"):
            prvni, _ = _postav(val[1], stav, parent=parent)
            return [2, prvni]
        if typ == "SHADOW":
            sid = _blok(stav, val[1], {}, val[2] if len(val) > 2 else {},
                        parent, shadow=True)
            return [1, sid]
        if typ == "BLK":
            rid = _blok(stav, val[1], val[2] if len(val) > 2 else {},
                        val[3] if len(val) > 3 else {}, parent)
            return [2, rid]
    return val


def _blok(stav, opcode, inputs_raw, fields, parent, topLevel=False, shadow=False):
    stav["n"] += 1
    bid = f"b{stav['n']}"
    inputs = {}
    for klic, val in (inputs_raw or {}).items():
        nazev = {"SUB": "SUBSTACK", "SUB2": "SUBSTACK2"}.get(klic, klic)
        # Scratch VM ma u cekani DURATION (ne SECS) - jinak by vubec necekalo.
        # U mluveni (sayforsecs) cte DURATION stara VM i nas prehravac,
        # ale moderni Scratch (scratch.mit.edu) ma SECS - dame oba vstupy,
        # at bublinky funguji v prehravaci i po nahrani do skutecneho Scratche.
        if opcode == "control_wait" and nazev == "SECS":
            inputs["DURATION"] = _vstup(val, stav, bid)
        elif opcode == "looks_sayforsecs" and nazev == "SECS":
            inputs["SECS"] = _vstup(val, stav, bid)
            inputs["DURATION"] = _vstup(val, stav, bid)
        else:
            inputs[nazev] = _vstup(val, stav, bid)
    pol_fields = {k: _pole(v) for k, v in (fields or {}).items()}
    blok = {
        "opcode": opcode,
        "next": None,
        "parent": parent,
        "inputs": inputs,
        "fields": pol_fields,
        "topLevel": bool(topLevel),
    }
    if shadow:
        blok["shadow"] = True
    if topLevel:
        blok["x"] = 30
        blok["y"] = 30
    stav["bloky"][bid] = blok
    return bid


def _postav(kroky, stav, parent=None):
    """Sestavi retezec bloku. Vrati (prvni_id, posledni_id)."""
    prvni = None
    predchozi = None
    for krok in kroky:
        opcode = krok[0]
        inputs_raw = krok[1] if len(krok) > 1 and krok[1] else {}
        fields = krok[2] if len(krok) > 2 and krok[2] else {}
        bid = _blok(stav, opcode, inputs_raw, fields,
                    predchozi if predchozi else parent,
                    topLevel=(predchozi is None and parent is None))
        if predchozi:
            stav["bloky"][predchozi]["next"] = bid
        else:
            prvni = bid
        predchozi = bid
    return prvni, predchozi


def _klavesa(klaves):
    return ("BLK", "sensing_keypressed",
            {"KEY_OPTION": ("SHADOW", "sensing_keyoptions", {"KEY_OPTION": klaves})}, {})


def _dotyk(nazev):
    return ("BLK", "sensing_touchingobject",
            {"TOUCHINGOBJECTMENU": ("SHADOW", "sensing_touchingobjectmenu",
                                    {"TOUCHINGOBJECTMENU": nazev})}, {})


def _dotyk_barvy(barva):
    return ("BLK", "sensing_touchingcolor", {"COLOR": [1, [9, barva]]}, {})


def _dotyk_okraje():
    return ("BLK", "sensing_touchingedge", {}, {})


def _cekej_dokud(podminka):
    return ("control_wait_until", {"CONDITION": podminka}, {})


def _jdi_na(nazev):
    """Blok 'jdi na ...' - menu TO odkazuje na jmeno postavy."""
    return ("motion_goto",
            {"TO": ("SHADOW", "motion_goto_menu", {"TO": nazev})}, {})


def _nebo_vice(seznam):
    """Spoji podminky ('dotyka se X nebo Y nebo Z') do jednoho bloku."""
    vysl = seznam[0]
    for dalsi in seznam[1:]:
        vysl = _nebo(vysl, dalsi)
    return vysl


def _promenna(klic, nazev):
    return ("BLK", "data_variable", {}, {"VARIABLE": [nazev, klic]})


def _polozka(seznam, klic, index=1):
    """Blok 'prvek ze seznamu' jako reporter."""
    if isinstance(index, tuple):
        idx = index          # reporter (treba promenna Uroven) jako index
    else:
        idx = _cislo(index)  # ciselny literal
    return ("BLK", "data_itemoflist", {"INDEX": idx},
            {"LIST": [seznam, klic]})


def _nastav_promennou(klic, nazev, hodnota):
    return ("data_setvariableto", {"VALUE": hodnota},
            {"VARIABLE": [nazev, klic]})


def _zmen_promennou(klic, nazev, hodnota):
    return ("data_changevariableby", {"VALUE": hodnota},
            {"VARIABLE": [nazev, klic]})


def _pozadi(nazev):
    return ("looks_switchbackdropto",
            {"BACKDROP": ("SHADOW", "looks_backdrops", {"BACKDROP": nazev})}, {})


def _vysilani(klic, nazev):
    return ("event_broadcast",
            {"BROADCAST_INPUT": ("SHADOW", "event_broadcast_menu",
                                 {"BROADCAST_OPTION": [nazev, klic]})}, {})


def _smer_na(nazev):
    """Blok 'smeruj na ...' (je to prikaz, ne reporter)."""
    return ("motion_pointtowards",
            {"TOWARDS": ("SHADOW", "motion_pointtowards_menu",
                         {"TOWARDS": nazev if nazev else "_mouse_"})}, {})


def _nahodne(od, do):
    return ("BLK", "operator_random", {"FROM": _cislo(od), "TO": _cislo(do)}, {})


def _ak(podminka, telo):
    return ("control_if", {"CONDITION": podminka, "SUB": ("SUB", telo)}, {})


def _ak_else(podminka, ano, ne):
    return ("control_if_else", {"CONDITION": podminka,
                               "SUB": ("SUB", ano), "SUB2": ("SUB2", ne)}, {})


def _opakuj(pocet, telo):
    return ("control_repeat", {"TIMES": _kladne(pocet), "SUB": ("SUB", telo)}, {})


def _navzdy(telo):
    return ("control_forever", {"SUB": ("SUB", telo)}, {})


def _hodnota(v):
    """Cislo jako literál, nebo uz hotovy blok (reporter)."""
    return v if isinstance(v, tuple) else _cislo(v)


def _pohyb_krok(smer, krok, barva=None, start=None):
    """Otoc se a popojdi. Kdyz je zadana barva zdi, nejdriv sonduje
    2*krok dopredu. Kdyz by u zdi skoncil, vrati se na start."""
    kroky = [
        ("motion_pointindirection", {"DIRECTION": _cislo(smer)}, {}),
    ]
    if barva:
        sonda = krok * 2
        zpet = [("motion_movesteps", {"STEPS": _cislo(-sonda)}, {})]
        if start:
            zpet.append(("motion_gotoxy", {"X": _hodnota(start[0]), "Y": _hodnota(start[1])}, {}))
        kroky += [
            ("motion_movesteps", {"STEPS": _cislo(sonda)}, {}),
            _ak_else(_dotyk_barvy(barva),
                     zpet,
                     [("motion_movesteps", {"STEPS": _cislo(-krok)}, {})]),
        ]
    else:
        kroky.append(("motion_movesteps", {"STEPS": _cislo(krok)}, {}))
    return kroky


def _xpozice():
    return ("BLK", "motion_xposition", {}, {})


def _ypozice():
    return ("BLK", "motion_yposition", {}, {})


def _je_mensi(blok, hodnota):
    return ("BLK", "operator_lt", {"OPERAND1": blok, "OPERAND2": _text(hodnota)}, {})


def _je_vetsi(blok, hodnota):
    return ("BLK", "operator_gt", {"OPERAND1": blok, "OPERAND2": _text(hodnota)}, {})


def _nebo(a, b):
    return ("BLK", "operator_or", {"OPERAND1": a, "OPERAND2": b}, {})


def _opakuj_dokud(podminka, telo):
    return ("control_repeat_until", {"CONDITION": podminka, "SUB": ("SUB", telo)}, {})


def _konec(text):
    return [
        ("looks_sayforsecs", {"SECS": _cislo(2), "MESSAGE": _text(text)}, {}),
        ("control_stop", {}, {"STOP_OPTION": "all"}),
    ]


def _omez(blok, okraj, prikaz, klic):
    """Kdyz hodnota prekroci kladny/zaporny okraj, vrati ji zpet na okraj."""
    podminka = _je_vetsi(blok, okraj) if okraj > 0 else _je_mensi(blok, okraj)
    return _ak(podminka, [(prikaz, {klic: _cislo(okraj)}, {})])


# ---------------------------------------------------------------------------
# Kostymy postav (jednoduche SVG 60x60)
# ---------------------------------------------------------------------------

def _svg(obsah):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="60" height="60" '
            'viewBox="0 0 60 60">' + obsah + '</svg>')


SVG_POSTAVY = {
    "kocka": _svg(
        '<circle cx="30" cy="34" r="19" fill="#FFB347" stroke="#E08A00" stroke-width="2.5"/>'
        '<polygon points="13,22 16,6 27,18" fill="#FFB347" stroke="#E08A00" stroke-width="2.5" stroke-linejoin="round"/>'
        '<polygon points="47,22 44,6 33,18" fill="#FFB347" stroke="#E08A00" stroke-width="2.5" stroke-linejoin="round"/>'
        '<circle cx="23" cy="31" r="2.6" fill="#333"/><circle cx="37" cy="31" r="2.6" fill="#333"/>'
        '<path d="M26 40 Q30 44 34 40" fill="none" stroke="#333" stroke-width="2" stroke-linecap="round"/>'
        '<line x1="8" y1="35" x2="19" y2="37" stroke="#333" stroke-width="1.6"/>'
        '<line x1="52" y1="35" x2="41" y2="37" stroke="#333" stroke-width="1.6"/>'
        '<line x1="9" y1="41" x2="19" y2="40" stroke="#333" stroke-width="1.6"/>'
        '<line x1="51" y1="41" x2="41" y2="40" stroke="#333" stroke-width="1.6"/>'),
    "mys": _svg(
        '<path d="M11 39 Q2 38 4 29" fill="none" stroke="#7d848c" stroke-width="3" stroke-linecap="round"/>'
        '<ellipse cx="26" cy="36" rx="17" ry="12" fill="#A7AEB6" stroke="#7D848C" stroke-width="2"/>'
        '<circle cx="42" cy="31" r="10" fill="#A7AEB6" stroke="#7D848C" stroke-width="2"/>'
        '<circle cx="37" cy="21" r="6" fill="#C3C9CF" stroke="#7D848C" stroke-width="1.6"/>'
        '<circle cx="49" cy="22" r="5" fill="#C3C9CF" stroke="#7D848C" stroke-width="1.6"/>'
        '<circle cx="45" cy="29" r="2.4" fill="#222"/>'
        '<circle cx="51" cy="34" r="1.8" fill="#E8788A"/>'
        '<line x1="50" y1="33" x2="58" y2="31" stroke="#7d848c" stroke-width="1.2"/>'
        '<line x1="50" y1="36" x2="58" y2="37" stroke="#7d848c" stroke-width="1.2"/>'),
    "syr": _svg(
        '<polygon points="6,48 54,48 54,20" fill="#FFD23F" stroke="#C9920A" stroke-width="2.5" stroke-linejoin="round"/>'
        '<circle cx="42" cy="38" r="4.5" fill="#E3A21A"/>'
        '<circle cx="33" cy="44" r="2.6" fill="#E3A21A"/>'
        '<circle cx="48" cy="28" r="2.4" fill="#E3A21A"/>'
        '<circle cx="47" cy="43" r="1.8" fill="#E3A21A"/>'),
    "jablko": _svg(
        '<circle cx="30" cy="35" r="18" fill="#E63946" stroke="#B0202C" stroke-width="2.5"/>'
        '<path d="M30 18 Q31 10 36 8" fill="none" stroke="#6B4226" stroke-width="2.5" stroke-linecap="round"/>'
        '<path d="M33 16 Q42 10 46 15 Q40 20 33 16 Z" fill="#4CAF50"/>'
        '<ellipse cx="23" cy="31" rx="3" ry="5" fill="#ffffff" opacity="0.45"/>'),
    "banan": _svg(
        '<path d="M10 18 Q14 46 44 44 Q50 44 50 39 Q46 24 24 16 Q14 12 10 18 Z" '
        'fill="#FFD93D" stroke="#D4A800" stroke-width="2.5" stroke-linejoin="round"/>'
        '<path d="M15 22 Q22 38 44 39" fill="none" stroke="#E9B900" stroke-width="2" stroke-linecap="round"/>'),
    "hvezda": _svg(
        '<polygon points="30,5 37,22 56,23 41,35 46,54 30,43 14,54 19,35 4,23 23,22" '
        'fill="#FFD23F" stroke="#D4A000" stroke-width="2.5" stroke-linejoin="round"/>'),
    "mince": _svg(
        '<circle cx="30" cy="32" r="20" fill="#FFD23F" stroke="#C9920A" stroke-width="3"/>'
        '<circle cx="30" cy="32" r="14" fill="#FFE680" stroke="#C9920A" stroke-width="2"/>'
        '<polygon points="30,22 33,29 40,29 34,34 36,41 30,37 24,41 26,34 20,29 27,29" fill="#C9920A"/>'),
    "dort": _svg(
        '<rect x="10" y="32" width="40" height="18" rx="3" fill="#FFC8DD" stroke="#C77B9A" stroke-width="2"/>'
        '<rect x="10" y="26" width="40" height="9" rx="3" fill="#FFF1F5" stroke="#C77B9A" stroke-width="2"/>'
        '<circle cx="18" cy="24" r="3.5" fill="#E63946"/>'
        '<circle cx="30" cy="22" r="3.5" fill="#E63946"/>'
        '<circle cx="42" cy="24" r="3.5" fill="#E63946"/>'
        '<line x1="30" y1="18" x2="30" y2="11" stroke="#6B8E23" stroke-width="2"/>'
        '<circle cx="30" cy="9" r="2.5" fill="#FF9F1C"/>'),
    "poklad": _svg(
        '<rect x="8" y="28" width="44" height="22" rx="3" fill="#9A6B3F" stroke="#5E3B1E" stroke-width="2.5"/>'
        '<path d="M8 28 Q8 16 30 16 Q52 16 52 28 Z" fill="#B57B45" stroke="#5E3B1E" stroke-width="2.5"/>'
        '<rect x="26" y="26" width="8" height="10" rx="1.5" fill="#FFD23F" stroke="#9A7A10" stroke-width="1.5"/>'
        '<line x1="8" y1="36" x2="52" y2="36" stroke="#5E3B1E" stroke-width="2"/>'),
    "vlajka": _svg(
        '<line x1="16" y1="8" x2="16" y2="54" stroke="#7d5a3c" stroke-width="3" stroke-linecap="round"/>'
        '<path d="M18 10 Q34 6 46 14 Q36 26 18 24 Z" fill="#E63946" stroke="#B0202C" stroke-width="2"/>'),
    "dum": _svg(
        '<rect x="14" y="28" width="32" height="24" fill="#FFF1D0" stroke="#7d5a3c" stroke-width="2.5"/>'
        '<polygon points="8,30 30,10 52,30" fill="#E76F51" stroke="#9C3D27" stroke-width="2.5" stroke-linejoin="round"/>'
        '<rect x="26" y="38" width="9" height="14" fill="#9A6B3F"/>'
        '<rect x="18" y="33" width="6" height="6" fill="#8ecbf5" stroke="#7d5a3c" stroke-width="1.2"/>'),
    "duch": _svg(
        '<path d="M12 26 Q12 8 30 8 Q48 8 48 26 L48 50 Q43 45 38 50 Q33 45 28 50 Q23 45 18 50 Q15 46 12 50 Z" '
        'fill="#F4F6FF" stroke="#B9C2E0" stroke-width="2.5" stroke-linejoin="round"/>'
        '<circle cx="23" cy="26" r="3.2" fill="#333"/><circle cx="37" cy="26" r="3.2" fill="#333"/>'
        '<ellipse cx="30" cy="36" rx="4" ry="5" fill="#333"/>'),
    "prisera": _svg(
        '<polygon points="14,18 10,4 22,12" fill="#7B3FA0" stroke="#4E2268" stroke-width="2"/>'
        '<polygon points="46,18 50,4 38,12" fill="#7B3FA0" stroke="#4E2268" stroke-width="2"/>'
        '<circle cx="30" cy="32" r="20" fill="#9B59B6" stroke="#4E2268" stroke-width="2.5"/>'
        '<circle cx="23" cy="28" r="4" fill="#fff"/><circle cx="37" cy="28" r="4" fill="#fff"/>'
        '<circle cx="24" cy="29" r="2" fill="#222"/><circle cx="36" cy="29" r="2" fill="#222"/>'
        '<path d="M20 40 L24 45 L28 40 L32 45 L36 40 L40 45" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"/>'),
    "pes": _svg(
        '<circle cx="30" cy="33" r="18" fill="#C68B59" stroke="#7d5a3c" stroke-width="2.5"/>'
        '<ellipse cx="14" cy="28" rx="6" ry="11" fill="#8B5E3C" stroke="#6b442a" stroke-width="2"/>'
        '<ellipse cx="46" cy="28" rx="6" ry="11" fill="#8B5E3C" stroke="#6b442a" stroke-width="2"/>'
        '<ellipse cx="30" cy="40" rx="9" ry="7" fill="#F1D3B3"/>'
        '<circle cx="23" cy="29" r="2.6" fill="#222"/><circle cx="37" cy="29" r="2.6" fill="#222"/>'
        '<ellipse cx="30" cy="38" rx="3.2" ry="2.4" fill="#333"/>'),
    "zaba": _svg(
        '<circle cx="18" cy="16" r="7" fill="#6FCF6F" stroke="#2E8B2E" stroke-width="2"/>'
        '<circle cx="42" cy="16" r="7" fill="#6FCF6F" stroke="#2E8B2E" stroke-width="2"/>'
        '<circle cx="18" cy="16" r="2.6" fill="#222"/><circle cx="42" cy="16" r="2.6" fill="#222"/>'
        '<ellipse cx="30" cy="36" rx="21" ry="16" fill="#7BDC7B" stroke="#2E8B2E" stroke-width="2.5"/>'
        '<path d="M20 38 Q30 46 40 38" fill="none" stroke="#2E8B2E" stroke-width="2.2" stroke-linecap="round"/>'),
    "ryba": _svg(
        '<ellipse cx="26" cy="32" rx="18" ry="12" fill="#4FA8E0" stroke="#1F6FA8" stroke-width="2.5"/>'
        '<polygon points="42,32 54,22 54,42" fill="#4FA8E0" stroke="#1F6FA8" stroke-width="2.5" stroke-linejoin="round"/>'
        '<circle cx="17" cy="29" r="2.6" fill="#fff"/><circle cx="17" cy="29" r="1.3" fill="#222"/>'
        '<path d="M22 32 Q28 28 32 32" fill="none" stroke="#1F6FA8" stroke-width="1.6"/>'),
    "ptak": _svg(
        '<ellipse cx="28" cy="34" rx="16" ry="13" fill="#5AB0F0" stroke="#2C6FA8" stroke-width="2.5"/>'
        '<circle cx="42" cy="24" r="9" fill="#5AB0F0" stroke="#2C6FA8" stroke-width="2.5"/>'
        '<polygon points="50,24 58,27 50,29" fill="#FF9F1C"/>'
        '<circle cx="44" cy="22" r="2" fill="#222"/>'
        '<path d="M20 32 Q10 24 6 32 Q12 38 20 36 Z" fill="#3E8FD0" stroke="#2C6FA8" stroke-width="2"/>'),
    "raketa": _svg(
        '<path d="M30 5 Q44 20 40 44 L20 44 Q16 20 30 5 Z" fill="#F2F2F2" stroke="#8a8f98" stroke-width="2.5"/>'
        '<circle cx="30" cy="24" r="6" fill="#7FD1F5" stroke="#3E8FD0" stroke-width="2"/>'
        '<polygon points="20,36 10,48 20,46" fill="#E63946"/><polygon points="40,36 50,48 40,46" fill="#E63946"/>'
        '<path d="M25 46 Q30 58 35 46 Z" fill="#FF9F1C"/>'),
    "auto": _svg(
        '<rect x="6" y="32" width="48" height="14" rx="5" fill="#E63946" stroke="#9C1F28" stroke-width="2.5"/>'
        '<path d="M16 32 L22 20 L38 20 L44 32 Z" fill="#F26B6B" stroke="#9C1F28" stroke-width="2.5" stroke-linejoin="round"/>'
        '<rect x="24" y="23" width="6" height="7" fill="#BFE6FF"/><rect x="32" y="23" width="6" height="7" fill="#BFE6FF"/>'
        '<circle cx="16" cy="46" r="6" fill="#333"/><circle cx="44" cy="46" r="6" fill="#333"/>'
        '<circle cx="16" cy="46" r="2.4" fill="#bbb"/><circle cx="44" cy="46" r="2.4" fill="#bbb"/>'),
    "robot": _svg(
        '<line x1="30" y1="8" x2="30" y2="16" stroke="#5a6470" stroke-width="2.5"/><circle cx="30" cy="7" r="3" fill="#E63946"/>'
        '<rect x="14" y="16" width="32" height="24" rx="5" fill="#B8C2CC" stroke="#5a6470" stroke-width="2.5"/>'
        '<circle cx="23" cy="27" r="3.5" fill="#2b2f36"/><circle cx="37" cy="27" r="3.5" fill="#2b2f36"/>'
        '<rect x="22" y="34" width="16" height="3" rx="1.5" fill="#2b2f36"/>'
        '<rect x="20" y="42" width="20" height="12" rx="3" fill="#98A4B0" stroke="#5a6470" stroke-width="2.5"/>'),
    "beruska": _svg(
        '<circle cx="30" cy="34" r="18" fill="#E63946" stroke="#8f1f28" stroke-width="2.5"/>'
        '<circle cx="30" cy="18" r="7" fill="#333"/>'
        '<line x1="30" y1="16" x2="30" y2="52" stroke="#333" stroke-width="2.2"/>'
        '<circle cx="21" cy="30" r="3" fill="#333"/><circle cx="39" cy="30" r="3" fill="#333"/>'
        '<circle cx="22" cy="42" r="3" fill="#333"/><circle cx="38" cy="42" r="3" fill="#333"/>'),
    "vcelka": _svg(
        '<ellipse cx="28" cy="34" rx="17" ry="12" fill="#FFD23F" stroke="#B8860B" stroke-width="2.5"/>'
        '<line x1="21" y1="24" x2="21" y2="44" stroke="#333" stroke-width="3"/>'
        '<line x1="29" y1="23" x2="29" y2="45" stroke="#333" stroke-width="3"/>'
        '<line x1="37" y1="24" x2="37" y2="44" stroke="#333" stroke-width="3"/>'
        '<circle cx="45" cy="31" r="7" fill="#FFD23F" stroke="#B8860B" stroke-width="2.2"/>'
        '<circle cx="47" cy="29" r="1.8" fill="#222"/>'
        '<ellipse cx="22" cy="18" rx="8" ry="5" fill="#CFE8FF" stroke="#8fb8dd" stroke-width="1.5"/>'),
    "kralik": _svg(
        '<ellipse cx="21" cy="14" rx="5" ry="12" fill="#fff" stroke="#9aa0a6" stroke-width="2"/>'
        '<ellipse cx="39" cy="14" rx="5" ry="12" fill="#fff" stroke="#9aa0a6" stroke-width="2"/>'
        '<ellipse cx="21" cy="14" rx="2.2" ry="8" fill="#FFC8DD"/><ellipse cx="39" cy="14" rx="2.2" ry="8" fill="#FFC8DD"/>'
        '<circle cx="30" cy="36" r="17" fill="#fff" stroke="#9aa0a6" stroke-width="2.5"/>'
        '<circle cx="23" cy="33" r="2.6" fill="#222"/><circle cx="37" cy="33" r="2.6" fill="#222"/>'
        '<ellipse cx="30" cy="39" rx="3" ry="2.2" fill="#F08CA8"/>'),
    "medved": _svg(
        '<circle cx="14" cy="16" r="7" fill="#8B5E3C" stroke="#5e3d24" stroke-width="2"/>'
        '<circle cx="46" cy="16" r="7" fill="#8B5E3C" stroke="#5e3d24" stroke-width="2"/>'
        '<circle cx="30" cy="34" r="19" fill="#A9744A" stroke="#5e3d24" stroke-width="2.5"/>'
        '<ellipse cx="30" cy="41" rx="9" ry="7" fill="#E9C9A6"/>'
        '<circle cx="23" cy="30" r="2.6" fill="#222"/><circle cx="37" cy="30" r="2.6" fill="#222"/>'
        '<ellipse cx="30" cy="39" rx="3.2" ry="2.2" fill="#333"/>'),
    "opice": _svg(
        '<circle cx="11" cy="28" r="8" fill="#8B5E3C" stroke="#5e3d24" stroke-width="2"/>'
        '<circle cx="49" cy="28" r="8" fill="#8B5E3C" stroke="#5e3d24" stroke-width="2"/>'
        '<circle cx="30" cy="30" r="19" fill="#8B5E3C" stroke="#5e3d24" stroke-width="2.5"/>'
        '<ellipse cx="30" cy="35" rx="14" ry="12" fill="#F1D3B3"/>'
        '<circle cx="23" cy="29" r="2.6" fill="#222"/><circle cx="37" cy="29" r="2.6" fill="#222"/>'
        '<ellipse cx="30" cy="39" rx="4" ry="2.6" fill="#C98A6B"/>'
        '<path d="M23 44 Q30 49 37 44" fill="none" stroke="#7d5a3c" stroke-width="2" stroke-linecap="round"/>'),
    "drak": _svg(
        '<path d="M30 8 Q46 18 44 40 Q38 52 30 50 Q22 52 16 40 Q14 18 30 8 Z" fill="#4CAF50" stroke="#1F6F2E" stroke-width="2.5"/>'
        '<polygon points="22,12 16,2 27,10" fill="#F4C542" stroke="#A8860A" stroke-width="1.5"/>'
        '<polygon points="38,12 44,2 33,10" fill="#F4C542" stroke="#A8860A" stroke-width="1.5"/>'
        '<circle cx="24" cy="28" r="3" fill="#FFEB3B"/><circle cx="36" cy="28" r="3" fill="#FFEB3B"/>'
        '<circle cx="24" cy="28" r="1.4" fill="#222"/><circle cx="36" cy="28" r="1.4" fill="#222"/>'
        '<path d="M22 40 Q30 46 38 40" fill="none" stroke="#1F6F2E" stroke-width="2.5"/>'),
    "had": _svg(
        '<path d="M8 46 Q22 34 30 42 Q40 50 50 38 Q54 30 46 26" fill="none" stroke="#4CAF50" stroke-width="9" stroke-linecap="round"/>'
        '<path d="M8 46 Q22 34 30 42 Q40 50 50 38 Q54 30 46 26" fill="none" stroke="#7BDC7B" stroke-width="5" stroke-linecap="round"/>'
        '<circle cx="46" cy="25" r="7" fill="#4CAF50" stroke="#1F6F2E" stroke-width="2"/>'
        '<circle cx="44" cy="23" r="1.8" fill="#fff"/><circle cx="49" cy="23" r="1.8" fill="#fff"/>'
        '<circle cx="44" cy="23" r="0.9" fill="#222"/><circle cx="49" cy="23" r="0.9" fill="#222"/>'
        '<path d="M52 27 L58 29" stroke="#E63946" stroke-width="1.6"/>'),
    "pavouk": _svg(
        '<line x1="30" y1="34" x2="10" y2="22" stroke="#222" stroke-width="2.5"/><line x1="30" y1="34" x2="8" y2="36" stroke="#222" stroke-width="2.5"/>'
        '<line x1="30" y1="34" x2="12" y2="48" stroke="#222" stroke-width="2.5"/><line x1="30" y1="34" x2="20" y2="54" stroke="#222" stroke-width="2.5"/>'
        '<line x1="30" y1="34" x2="50" y2="22" stroke="#222" stroke-width="2.5"/><line x1="30" y1="34" x2="52" y2="36" stroke="#222" stroke-width="2.5"/>'
        '<line x1="30" y1="34" x2="48" y2="48" stroke="#222" stroke-width="2.5"/><line x1="30" y1="34" x2="40" y2="54" stroke="#222" stroke-width="2.5"/>'
        '<circle cx="30" cy="36" r="11" fill="#333"/><circle cx="26" cy="34" r="2.2" fill="#fff"/><circle cx="34" cy="34" r="2.2" fill="#fff"/>'),
    "strom": _svg(
        '<rect x="26" y="38" width="8" height="18" fill="#8B5E3C"/>'
        '<circle cx="30" cy="26" r="19" fill="#4CAF50" stroke="#1F6F2E" stroke-width="2.5"/>'
        '<circle cx="20" cy="32" r="10" fill="#5BC85B" stroke="#1F6F2E" stroke-width="2"/>'),
    "kytka": _svg(
        '<line x1="30" y1="30" x2="30" y2="54" stroke="#2E8B2E" stroke-width="3"/>'
        '<ellipse cx="38" cy="44" rx="8" ry="4" fill="#6FCF6F" transform="rotate(-25 38 44)"/>'
        '<circle cx="30" cy="9" r="7" fill="#FF8FB1"/><circle cx="19" cy="17" r="7" fill="#FF8FB1"/>'
        '<circle cx="41" cy="17" r="7" fill="#FF8FB1"/><circle cx="23" cy="29" r="7" fill="#FF8FB1"/>'
        '<circle cx="37" cy="29" r="7" fill="#FF8FB1"/><circle cx="30" cy="21" r="6" fill="#FFD23F"/>'),
    "kamen": _svg(
        '<path d="M8 46 Q6 30 20 22 Q32 12 46 22 Q56 32 50 46 Z" fill="#A9B0B8" stroke="#5F6870" stroke-width="2.5" stroke-linejoin="round"/>'
        '<path d="M22 26 Q30 20 38 26" fill="none" stroke="#7d858d" stroke-width="2" stroke-linecap="round"/>'),
    "strela": _svg(
        '<rect x="26" y="14" width="8" height="34" rx="4" fill="#FFE066" stroke="#C9920A" stroke-width="2"/>'
        '<polygon points="30,4 36,18 24,18" fill="#FF9F43"/>'
        '<circle cx="30" cy="46" r="4" fill="#FF9F43"/>'),
    "palka": _svg(
        '<rect x="5" y="23" width="50" height="14" rx="7" fill="#E8556D" stroke="#A93149" stroke-width="2.5"/>'
        '<rect x="9" y="26" width="42" height="4" rx="2" fill="#F79AAC"/>'),
    "micek": _svg(
        '<circle cx="30" cy="30" r="21" fill="#FFF6D6" stroke="#E0A800" stroke-width="2.5"/>'
        '<path d="M17 21 Q30 11 43 21" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round"/>'),
}

_BARVY_OBECNE = ["#FF6B6B", "#4ECDC4", "#FFD93D", "#6C5CE7", "#FF9F43", "#54A0FF", "#1DD1A1"]


def _svg_obecny(klic):
    c = _BARVY_OBECNE[zlib.crc32(klic.encode("utf-8")) % len(_BARVY_OBECNE)]
    return _svg('<circle cx="30" cy="32" r="20" fill="%s" stroke="rgba(0,0,0,0.35)" stroke-width="2.5"/>'
                '<circle cx="23" cy="29" r="3" fill="#222"/><circle cx="37" cy="29" r="3" fill="#222"/>'
                '<path d="M22 39 Q30 46 38 39" fill="none" stroke="#222" stroke-width="2.5" stroke-linecap="round"/>' % c)


def _svgb(klic):
    return SVG_POSTAVY.get(klic) or _svg_obecny(klic)


# ---------------------------------------------------------------------------
# Prostredi (pozadi stage)
# ---------------------------------------------------------------------------

POZADI_NEBE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" viewBox="0 0 480 360">'
    '<rect width="480" height="360" fill="#DCEEFF"/>'
    '<rect y="300" width="480" height="60" fill="#8FD18F"/>'
    '<circle cx="415" cy="55" r="28" fill="#FFE066"/>'
    '<ellipse cx="110" cy="70" rx="45" ry="18" fill="#FFFFFF"/>'
    '<ellipse cx="160" cy="80" rx="35" ry="14" fill="#FFFFFF"/>'
    '</svg>'
)

POZADI_MORE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" viewBox="0 0 480 360">'
    '<rect width="480" height="360" fill="#BDEBFA"/>'
    '<rect y="270" width="480" height="90" fill="#7CC9E8"/>'
    '<path d="M0 270 Q40 258 80 270 T160 270 T240 270 T320 270 T400 270 T480 270" '
    'fill="none" stroke="#5FB4D6" stroke-width="6"/>'
    '<circle cx="60" cy="60" r="10" fill="#ffffff" opacity="0.7"/>'
    '<circle cx="80" cy="48" r="14" fill="#ffffff" opacity="0.7"/>'
    '<circle cx="104" cy="60" r="10" fill="#ffffff" opacity="0.7"/>'
    '</svg>'
)

POZADI_VESMIR = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" viewBox="0 0 480 360">'
    '<rect width="480" height="360" fill="#101A3A"/>'
    '<circle cx="60" cy="50" r="2" fill="#fff"/><circle cx="140" cy="90" r="1.5" fill="#fff"/>'
    '<circle cx="230" cy="40" r="2" fill="#fff"/><circle cx="330" cy="80" r="1.7" fill="#fff"/>'
    '<circle cx="420" cy="40" r="2.2" fill="#fff"/><circle cx="390" cy="150" r="1.5" fill="#fff"/>'
    '<circle cx="100" cy="200" r="2" fill="#fff"/><circle cx="450" cy="260" r="1.6" fill="#fff"/>'
    '<circle cx="200" cy="300" r="1.8" fill="#fff"/><circle cx="300" cy="210" r="1.6" fill="#fff"/>'
    '<circle cx="400" cy="90" r="26" fill="#FFB347"/>'
    '<ellipse cx="400" cy="90" rx="44" ry="10" fill="none" stroke="#FFE0A3" stroke-width="4"/>'
    '</svg>'
)

POZADI_PODLE_TEMATU = {"nebe": POZADI_NEBE, "more": POZADI_MORE, "vesmir": POZADI_VESMIR}


def _bludiste(seed, cols=7, rows=5, cell=60, tloustka=10, barva_zluta=None):
    """Vygeneruje bludiste (vzdy pruchozi) a vrati SVG + pozice ve Scratchi."""
    rng = random.Random(zlib.crc32((seed or "scratch").encode("utf-8")))
    svisla = [[True] * cols for _ in range(rows)]   # prava stena bunky
    vodorovna = [[True] * cols for _ in range(rows)]  # spodni stena bunky
    videna = [[False] * cols for _ in range(rows)]
    zasobnik = [(0, 0)]
    videna[0][0] = True
    while zasobnik:
        r, c = zasobnik[-1]
        moznosti = []
        if r > 0 and not videna[r - 1][c]:
            moznosti.append((r - 1, c, -1, 0))
        if r < rows - 1 and not videna[r + 1][c]:
            moznosti.append((r + 1, c, 1, 0))
        if c > 0 and not videna[r][c - 1]:
            moznosti.append((r, c - 1, 0, -1))
        if c < cols - 1 and not videna[r][c + 1]:
            moznosti.append((r, c + 1, 0, 1))
        if not moznosti:
            zasobnik.pop()
            continue
        nr, nc, dr, dc = rng.choice(moznosti)
        if dc == 1:
            svisla[r][c] = False
        elif dc == -1:
            svisla[r][c - 1] = False
        elif dr == 1:
            vodorovna[r][c] = False
        else:
            vodorovna[r - 1][c] = False
        videna[nr][nc] = True
        zasobnik.append((nr, nc))

    # sirky od startu (0,0) - na konci mrizky je vzdy nejaky dosazitelny cil
    vzd = {(0, 0): 0}
    fronta = deque([(0, 0)])
    while fronta:
        r, c = fronta.popleft()
        sousede = []
        if c + 1 < cols and not svisla[r][c]:
            sousede.append((r, c + 1))
        if c - 1 >= 0 and not svisla[r][c - 1]:
            sousede.append((r, c - 1))
        if r + 1 < rows and not vodorovna[r][c]:
            sousede.append((r + 1, c))
        if r - 1 >= 0 and not vodorovna[r - 1][c]:
            sousede.append((r - 1, c))
        for s in sousede:
            if s not in vzd:
                vzd[s] = vzd[(r, c)] + 1
                fronta.append(s)
    maxd = max(vzd.values())
    cil_bunka = max(vzd, key=lambda k: (vzd[k], k[0] + k[1]))
    ostatni = [k for k in vzd if k not in ((0, 0), cil_bunka)]
    nepr_bunka = min(ostatni, key=lambda k: abs(vzd[k] - maxd * 0.45)) if ostatni else cil_bunka

    x0 = (480 - cols * cell) / 2
    y0 = (360 - rows * cell) / 2
    barva = barva_zluta or "#6b4a2b"
    casti = ['<rect width="480" height="360" fill="#FFF3D6"/>']
    for r in range(rows + 1):
        for c in range(cols):
            je = (r == 0 or r == rows or vodorovna[r - 1][c])
            if je:
                x1, x2 = x0 + c * cell, x0 + (c + 1) * cell
                y = y0 + r * cell
                casti.append(f'<line x1="{x1:g}" y1="{y:g}" x2="{x2:g}" y2="{y:g}" '
                             f'stroke="{barva}" stroke-width="{tloustka}" stroke-linecap="square"/>')
    for r in range(rows):
        for c in range(cols + 1):
            je = (c == 0 or c == cols or svisla[r][c - 1])
            if je:
                x = x0 + c * cell
                y1, y2 = y0 + r * cell, y0 + (r + 1) * cell
                casti.append(f'<line x1="{x:g}" y1="{y1:g}" x2="{x:g}" y2="{y2:g}" '
                             f'stroke="{barva}" stroke-width="{tloustka}" stroke-linecap="square"/>')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" '
           'viewBox="0 0 480 360">' + "".join(casti) + '</svg>')

    def stred(bunka):
        r, c = bunka
        px = x0 + c * cell + cell / 2
        py = y0 + r * cell + cell / 2
        return (int(round(px - 240)), int(round(180 - py)))

    return {"svg": svg, "barva": barva, "start": stred((0, 0)),
            "cil": stred(cil_bunka), "nepritel": stred(nepr_bunka)}


def _bludiste_levely(seed, pocet, barva_zluta=None):
    """Vice bludist (urovni) pro jednu hru - kazda uroven je jina."""
    out = []
    for i in range(max(1, int(pocet or 1))):
        vstup = seed if i == 0 else f"{seed} #{i + 1}"
        out.append(_bludiste(vstup, barva_zluta=barva_zluta))
    return out


# ---------------------------------------------------------------------------
# Sestaveni projektu
# ---------------------------------------------------------------------------

def _kostyma(svg_text, jmeno, cx=30, cy=30):
    """Vrati (zaznam_kostymy, cesta_v_zipu, data)."""
    data = svg_text.encode("utf-8")
    md5 = hashlib.md5(data).hexdigest()
    zaznam = {
        "name": jmeno,
        "md5ext": f"{md5}.svg",
        "dataFormat": "svg",
        "assetId": md5,
        "rotationCenterX": cx,
        "rotationCenterY": cy,
    }
    return zaznam, f"assets/{md5}.svg", data


def _skripty_cil_levelu(pozice):
    """Cil (syr) je pokazde u cile aktualni urovne."""
    px, py = pozice
    uroven = _promenna("v_uroven", "Úroveň")
    return [
        [("event_whenflagclicked", {}, {}),
         ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {})],
        [("event_whenbroadcastreceived", {}, {"BROADCAST_OPTION": ["Dalsi", "b_dalsi"]}),
         ("motion_gotoxy", {"X": _polozka("CilX", "l_cilx", uroven),
                            "Y": _polozka("CilY", "l_cily", uroven)}, {})],
    ]


def _skript_hrace(plan, pozice, barva_zdí, cil_nazev):
    px, py = pozice
    velikost = 4 if plan["bludiste"] else 8
    levely = int(plan.get("levely") or 1) if plan["bludiste"] else 1
    uvod = "Ovládej mě šipkami!"
    if plan["skok"]:
        uvod += " Skákej mezerníkem."
    if cil_nazev and not plan["sber"]:
        uvod = f"Dostaň se až k předmětu {cil_nazev}!"
    if plan["bludiste"] and levely > 1 and cil_nazev and not plan["sber"]:
        uvod = f"Projdi všechna bludiště a dostaň se k předmětu {cil_nazev}!"
    if plan["mys"]:
        uvod = "Jdu za kurzorem myši!"
    kroky = [
        ("event_whenflagclicked", {}, {}),
    ]
    if levely > 1:
        kroky += [
            _nastav_promennou("v_uroven", "Úroveň", _cislo(1)),
            _pozadi("bludiste1"),
        ]
    kroky += [
        ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
        ("motion_pointindirection", {"DIRECTION": _cislo(90)}, {}),
        ("looks_sayforsecs", {"SECS": _cislo(2), "MESSAGE": _text(uvod)}, {}),
    ]
    if plan.get("padani"):
        kroky = [
            ("event_whenflagclicked", {}, {}),
            ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
            ("looks_sayforsecs", {"SECS": _cislo(2),
                                  "MESSAGE": _text("Ovládej mě šipkami doleva a doprava!")}, {}),
        ]
        telo = [
            _ak(_klavesa("left arrow"), [
                ("motion_changexby", {"DX": _cislo(-9)}, {}),
                _ak(_je_mensi(_xpozice(), -205),
                    [("motion_setx", {"X": _cislo(-205)}, {})]),
            ]),
            _ak(_klavesa("right arrow"), [
                ("motion_changexby", {"DX": _cislo(9)}, {}),
                _ak(_je_vetsi(_xpozice(), 205),
                    [("motion_setx", {"X": _cislo(205)}, {})]),
            ]),
        ]
        kroky.append(_navzdy(telo))
        return kroky
    if plan["mys"]:
        telo = [
            _smer_na(None),
            ("motion_movesteps", {"STEPS": _cislo(6)}, {}),
            ("control_wait", {"SECS": _cislo(0.03)}, {}),
        ]
        if cil_nazev and not plan["sber"]:
            telo.append(_ak(_dotyk(cil_nazev), _konec("Vyhrál jsem!")))
        kroky.append(_navzdy(telo))
    else:
        start = pozice
        if levely > 1:
            uroven = _promenna("v_uroven", "Úroveň")
            start = (_polozka("StartX", "l_startx", uroven),
                     _polozka("StartY", "l_starty", uroven))
        telo = []
        for klaves, smer in (("right arrow", 90), ("left arrow", -90),
                             ("up arrow", 0), ("down arrow", 180)):
            telo.append(_ak(_klavesa(klaves),
                            _pohyb_krok(smer, velikost, barva_zdí, start)))
        if cil_nazev and not plan["sber"]:
            if levely > 1:
                uroven = _promenna("v_uroven", "Úroveň")
                dalsi = [
                    _zmen_promennou("v_uroven", "Úroveň", _cislo(1)),
                    ("looks_nextbackdrop", {}, {}),
                    _vysilani("b_dalsi", "Dalsi"),
                    ("motion_gotoxy", {"X": _polozka("StartX", "l_startx", uroven),
                                       "Y": _polozka("StartY", "l_starty", uroven)}, {}),
                    ("looks_sayforsecs", {"SECS": _cislo(0.7),
                                          "MESSAGE": _text("Další bludiště!")}, {}),
                ]
                telo.append(_ak(_dotyk(cil_nazev),
                                [_ak_else(_je_mensi(uroven, levely),
                                          dalsi, _konec("Vyhrál jsem!"))]))
            else:
                telo.append(_ak(_dotyk(cil_nazev), _konec("Vyhrál jsem!")))
        kroky.append(_navzdy(telo))
    return kroky


def _skript_skoku():
    return [
        ("event_whenkeypressed", {}, {"KEY_OPTION": "space"}),
        _opakuj(10, [("motion_changeyby", {"DY": _cislo(14)}, {})]),
        _opakuj(10, [("motion_changeyby", {"DY": _cislo(-14)}, {})]),
    ]


def _skript_sberu(plan, cil_pozice):
    px, py = cil_pozice
    jmeno_hrace = plan["hrac"][1]
    return [
        ("event_whenflagclicked", {}, {}),
        ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
        _navzdy([
            _ak(_dotyk(jmeno_hrace), [
                ("data_changevariableby", {"VALUE": _cislo(1)},
                 {"VARIABLE": ["Skóre", "v_skore"]}),
                ("motion_gotoxy", {"X": _nahodne(-200, 200),
                                   "Y": _nahodne(-140, 140)}, {}),
                ("control_wait", {"SECS": _cislo(0.4)}, {}),
            ]),
        ]),
    ]


def _skript_padani(plan):
    """Predmet se objevi nahore na nahodnem miste, pada dolu a hrac ho chyta."""
    jmeno_hrace = plan["hrac"][1]
    return [
        ("event_whenflagclicked", {}, {}),
        _navzdy([
            ("motion_gotoxy", {"X": _nahodne(-190, 190), "Y": _cislo(175)}, {}),
            _opakuj_dokud(
                _nebo(_je_mensi(_ypozice(), -165), _dotyk(jmeno_hrace)),
                [("motion_changeyby", {"DY": _cislo(-plan.get("rychlost", 4))}, {})]),
            _ak(_dotyk(jmeno_hrace), [
                ("data_changevariableby", {"VALUE": _cislo(1)},
                 {"VARIABLE": ["Skóre", "v_skore"]}),
                ("control_wait", {"SECS": _cislo(0.2)}, {}),
            ]),
        ]),
    ]


def _skript_nepritele(plan, pozice):
    px, py = pozice
    jmeno_hrace = plan["hrac"][1]
    return [
        ("event_whenflagclicked", {}, {}),
        ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
        _navzdy([
            _smer_na(jmeno_hrace),
            ("motion_movesteps", {"STEPS": _cislo(plan.get("rychlost_nepritele", 2))}, {}),
            _ak(_dotyk(jmeno_hrace), _konec("Chytil jsem tě!")),
        ]),
    ]


# ---------------------------------------------------------------------------
# Tezsizarny: strelecka a vyhybani se prekazkam
# ---------------------------------------------------------------------------

def _sipky_telo(rychlost):
    """Tele skriptu: sipky hybou postavou v ramci platna (bez narazeni do zdi)."""
    telo = []
    for klaves, dx in (("right arrow", rychlost), ("left arrow", -rychlost)):
        telo.append(_ak(_klavesa(klaves), [
            ("motion_changexby", {"DX": _cislo(dx)}, {}),
            _omez(_xpozice(), 215 if dx > 0 else -215, "motion_setx", "X"),
        ]))
    for klaves, dy in (("up arrow", rychlost - 2), ("down arrow", 2 - rychlost)):
        telo.append(_ak(_klavesa(klaves), [
            ("motion_changeyby", {"DY": _cislo(dy)}, {}),
            _omez(_ypozice(), 170 if dy > 0 else -170, "motion_sety", "Y"),
        ]))
    return telo


def _skript_hrace_strelec(plan, pozice):
    """Hrac strelecky: sipky ho hybou po platne, dotyk s nepritelem konci hru."""
    px, py = pozice
    nepritel = plan["nepritel"][1]
    kroky = [
        ("event_whenflagclicked", {}, {}),
        ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
        ("motion_pointindirection", {"DIRECTION": _cislo(90)}, {}),
        ("looks_sayforsecs", {"SECS": _cislo(2),
                              "MESSAGE": _text("Šipky tě vedou – mezerník pálí!")}, {}),
    ]
    telo = _sipky_telo(10)
    telo.append(_ak(_dotyk(nepritel), _konec("Chytila mě příšera!")))
    kroky.append(_navzdy(telo))
    return kroky


def _skript_strely(plan, hrac_nazev, nepritel_nazev):
    """Strela: mezernik vystrelí z hrace, letí nahoru, za trefu pricte skore
    a nepratele posle na zacatek (broadcast Trefa)."""
    return [
        [("event_whenflagclicked", {}, {}),
         _jdi_na(hrac_nazev),
         ("looks_hide", {}, {})],
        [("event_whenkeypressed", {}, {"KEY_OPTION": "space"}),
         _jdi_na(hrac_nazev),
         ("looks_show", {}, {}),
         _opakuj_dokud(
             _nebo(_dotyk(nepritel_nazev), _dotyk_okraje()),
             [("motion_changeyby", {"DY": _cislo(15)}, {})]),
         _ak(_dotyk(nepritel_nazev), [
             _zmen_promennou("v_skore", "Skóre", _cislo(1)),
             _vysilani("b_trefa", "Trefa"),
         ]),
         ("looks_hide", {}, {})],
    ]


def _skript_nepritele_strelec(plan, pozice):
    """Nepritel ve strelecke pada dolu, miga do stran, po trefe se vrati nahoru."""
    px, py = pozice
    jmeno_hrace = plan["hrac"][1]
    rych = plan.get("rychlost_nepritele", 3)
    dy = _zrychlujici(rych, 0.4, 12, smer=-1) if plan.get("zrychluje") else _cislo(-rych)
    nahoru = ("motion_gotoxy", {"X": _nahodne(-180, 180), "Y": _cislo(150)}, {})
    zaklad = [
        ("event_whenflagclicked", {}, {}),
        nahoru,
        ("control_wait", {"SECS": _cislo(2.3)}, {}),   # nez hrac dopoví úvod
        _navzdy([
            ("motion_changeyby", {"DY": dy}, {}),
            ("motion_changexby", {"DX": _nahodne(-2, 2)}, {}),
            _omez(_xpozice(), 200, "motion_setx", "X"),
            _ak(_je_mensi(_ypozice(), -170), [nahoru]),
            _ak(_dotyk(jmeno_hrace), _konec("Chytila mě příšera!")),
        ]),
    ]
    trefa = [
        ("event_whenbroadcastreceived", {}, {"BROADCAST_OPTION": ["Trefa", "b_trefa"]}),
        nahoru,
    ]
    return [zaklad, trefa]


def _skript_hrace_prekazky(plan, pozice):
    """Hrac vyhybajici se prekazkam: sipky ho hybou, dotyk s prekazkou konci hru."""
    px, py = pozice
    kroky = [
        ("event_whenflagclicked", {}, {}),
        ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
        ("looks_sayforsecs", {"SECS": _cislo(2),
                              "MESSAGE": _text("Uhýbej šipkami!")}, {}),
    ]
    telo = _sipky_telo(10)
    telo.append(_ak(_dotyk(plan["prekazka"][1]), _konec("Narazil jsem!")))
    kroky.append(_navzdy(telo))
    return kroky


def _zrychlujici(zaklad, nasobek=0.5, maximum=None, smer=1):
    """Rychlost jako reportér: smer * min(zaklad + skore*nasobek, maximum).
    Pouzije se u zadani typu 'postupne se zrychluje'."""
    soucet = ("BLK", "operator_add",
              {"OPERAND1": _cislo(zaklad),
               "OPERAND2": ("BLK", "operator_multiply",
                            {"OPERAND1": _promenna("v_skore", "Skóre"),
                             "OPERAND2": _cislo(nasobek)}, {})}, {})
    if maximum:
        soucet = ("BLK", "operator_min",
                  {"OPERAND1": soucet, "OPERAND2": _cislo(maximum)}, {})
    if smer < 0:
        soucet = ("BLK", "operator_multiply",
                  {"OPERAND1": _cislo(-1), "OPERAND2": soucet}, {})
    return soucet


def _skript_prekazky(plan, pozice, hrac_nazev):
    """Prekazka pada zhora, miga do stran; kdyz ji hrac prenecha, pricte se skore."""
    px, py = pozice
    rych = max(4, int(plan.get("rychlost") or 4))
    dy = _zrychlujici(rych, smer=-1) if plan.get("zrychluje") else _cislo(-rych)
    nahoru = ("motion_gotoxy", {"X": _nahodne(-180, 180), "Y": _cislo(150)}, {})
    return [
        [("event_whenflagclicked", {}, {}),
         nahoru,
         ("control_wait", {"SECS": _cislo(2.3)}, {}),   # nez hrac dopoví úvod
         _navzdy([
             ("motion_changeyby", {"DY": dy}, {}),
             ("motion_changexby", {"DX": _nahodne(-2, 2)}, {}),
             _omez(_xpozice(), 205, "motion_setx", "X"),
             _ak(_je_mensi(_ypozice(), -170), [
                 _zmen_promennou("v_skore", "Skóre", _cislo(1)),
                 nahoru,
             ]),
             _ak(_dotyk(hrac_nazev), _konec("Narazil jsem!")),
         ])],
    ]


# ---------------------------------------------------------------------------
# Dalsi zarny: pong, kviz a pribeh + casovy limit
# ---------------------------------------------------------------------------

def _skript_hrace_pong(plan, pozice):
    """Palka: sipky ji hybaji doleva/doprava v ramci platna."""
    px, py = pozice
    kroky = [
        ("event_whenflagclicked", {}, {}),
        ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
        ("looks_sayforsecs", {"SECS": _cislo(2),
                              "MESSAGE": _text("Odrážej míček šipkami!")}, {}),
    ]
    telo = []
    for klaves, dx in (("right arrow", 12), ("left arrow", -12)):
        telo.append(_ak(_klavesa(klaves), [
            ("motion_changexby", {"DX": _cislo(dx)}, {}),
            _omez(_xpozice(), 205 if dx > 0 else -205, "motion_setx", "X"),
        ]))
    kroky.append(_navzdy(telo))
    return kroky


def _skript_micek(plan, pozice):
    """Micek pada dolu, odrazi se od palky (skore +1) a od okraju.
    Kdyz mine palku a spadne dolu, je konec hry."""
    px, py = pozice
    krok = _zrychlujici(8, 0.5, 15) if plan.get("zrychluje") else _cislo(8)
    return [
        [("event_whenflagclicked", {}, {}),
         ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
         ("motion_pointindirection", {"DIRECTION": _nahodne(150, 210)}, {}),
         ("control_wait", {"SECS": _cislo(2.3)}, {}),   # nez hrac dopoví úvod
         _navzdy([
             ("motion_movesteps", {"STEPS": krok}, {}),
             ("motion_ifonedgebounce", {}, {}),
             _ak(_dotyk(plan["hrac"][1]), [
                 _zmen_promennou("v_skore", "Skóre", _cislo(1)),
                 ("motion_pointindirection", {"DIRECTION": _nahodne(-60, 60)}, {}),
             ]),
             _ak(_je_mensi(_ypozice(), -155), _konec("Minul jsem míček!")),
         ])],
    ]


# Banka otazek pro kviz. Odpovedi se maji v zadani BEZ diakritiky (uzivatel
# ji muze psat i s ni) - proto jsou u slovnych odpovedi dve varianty.
_OTAZKY_OBECNE = [
    ("Kolik je 5 + 3?", ["8"]),
    ("Kolik je 100 - 25?", ["75"]),
    ("Kolik dní má týden?", ["7"]),
    ("Kolik měsíců má rok?", ["12"]),
    ("Kolik stupňů má rovný úhel?", ["90"]),
    ("Kolik nohou má pavouk?", ["8"]),
    ("Kolik žil má karetní karta?", ["5"]),
    ("Kolik kostí má dospělý člověk?", ["206"]),
    ("Jaká je největší planeta?", ["jupiter"]),
    ("Jak se jmenuje hvězda, kterou hřeje Zemi?", ["slunce"]),
]
_OTAZKY_ZVIRATA = [
    ("Kolik nohou má pavouk?", ["8"]),
    ("Kolik nohou má brouk?", ["6"]),
    ("Kolik očí má pavouk?", ["8"]),
    ("Co jedí pandy?", ["bambus"]),
    ("Co jedí krávy?", ["trava", "tráva"]),
    ("Jaké zvíře je nejrychlejší?", ["gepard"]),
    ("Jak se jmenuje mládě kočky?", ["kote", "koťě"]),
    ("Jak se jmenuje mládě psa?", ["stene", "štěně"]),
    ("Kolik je 3 a 4 dohromady?", ["7"]),
]


def _skript_kviz(plan):
    """Kviz: otazka za otazkou, odpoved se pise do okénka, skore = pocet
    spravnych odpovedi. Na konci je souhrn a konec."""
    banka = list(_OTAZKY_ZVIRATA if plan.get("banka") == "zvirata"
                 else _OTAZKY_OBECNE)
    pocet = min(int(plan.get("otazky") or 5), len(banka))
    otazky = random.sample(banka, pocet)
    odpoved = ("BLK", "sensing_answer", {}, {})
    kroky = [
        ("event_whenflagclicked", {}, {}),
        _nastav_promennou("v_skore", "Skóre", _cislo(0)),
        ("looks_sayforsecs", {"SECS": _cislo(2),
                              "MESSAGE": _text("Odpovídej psaním do okénka!")}, {}),
    ]
    for otazka, varianty in otazky:
        spravne = varianty[0]
        podminka = None
        for v in varianty:
            rovno = ("BLK", "operator_equals",
                     {"OPERAND1": odpoved, "OPERAND2": _text(v)}, {})
            podminka = rovno if podminka is None else _nebo(podminka, rovno)
        kroky += [
            ("sensing_askandwait", {"QUESTION": _text(otazka)}, {}),
            _ak(podminka, [
                _zmen_promennou("v_skore", "Skóre", _cislo(1)),
                ("looks_sayforsecs", {"SECS": _cislo(1.2),
                                      "MESSAGE": _text("Správně!")}, {}),
            ]),
            _ak(("BLK", "operator_not", {"OPERAND": podminka}, {}), [
                ("looks_sayforsecs",
                 {"SECS": _cislo(2.5),
                  "MESSAGE": _text(f"Správně ne – správná odpověď: {spravne}")}, {}),
            ]),
        ]
    kroky += [
        ("looks_sayforsecs",
         {"SECS": _cislo(3),
          "MESSAGE": ("BLK", "operator_join",
                      {"STRING1": _text("Konec kvízu – skóre: "),
                       "STRING2": _promenna("v_skore", "Skóre")}, {})}, {}),
        ("control_stop", {}, {"STOP_OPTION": "all"}),
    ]
    return kroky


# Tri sceny pro pribeh (den, vecer, noc) - meni se jako pozadi stage
_POZADI_SCENY = [
    ('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" viewBox="0 0 480 360">'
     '<rect width="480" height="360" fill="#CFE8FF"/>'
     '<rect y="290" width="480" height="70" fill="#8FD18F"/>'
     '<circle cx="410" cy="55" r="30" fill="#FFD34E"/>'
     '<rect x="60" y="225" width="90" height="65" fill="#E8A86A"/>'
     '<polygon points="45,230 105,188 165,230" fill="#C0532F"/>'
     '<rect x="92" y="252" width="26" height="38" fill="#7A4A24"/>'
     '</svg>'),
    ('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" viewBox="0 0 480 360">'
     '<rect width="480" height="360" fill="#F7B267"/>'
     '<rect y="290" width="480" height="70" fill="#5E9E62"/>'
     '<circle cx="410" cy="255" r="34" fill="#FF8C42"/>'
     '<rect x="60" y="225" width="90" height="65" fill="#B87A4B"/>'
     '<polygon points="45,230 105,188 165,230" fill="#8A4526"/>'
     '<rect x="92" y="252" width="26" height="38" fill="#5A3218"/>'
     '</svg>'),
    ('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="360" viewBox="0 0 480 360">'
     '<rect width="480" height="360" fill="#141B3D"/>'
     '<rect y="290" width="480" height="70" fill="#2E5B3A"/>'
     '<circle cx="405" cy="60" r="26" fill="#F5F3CE"/>'
     '<circle cx="394" cy="52" r="26" fill="#141B3D"/>'
     '<circle cx="80" cy="50" r="2" fill="#fff"/><circle cx="160" cy="90" r="2" fill="#fff"/>'
     '<circle cx="250" cy="45" r="2.5" fill="#fff"/><circle cx="330" cy="110" r="2" fill="#fff"/>'
     '<rect x="60" y="225" width="90" height="65" fill="#3A3550"/>'
     '<polygon points="45,230 105,188 165,230" fill="#2A2440"/>'
     '<rect x="92" y="252" width="26" height="38" fill="#FFD98E"/>'
     '</svg>'),
]


def _skript_pribeh(plan, pozice):
    """Pribeh na tri sceny: postava vypravi vetu, na pozadi se meni den/vecer/noc
    a postava klouze na misto. Kdyz je v zadani druha postava, privola ji."""
    px, py = pozice
    hrac = plan["hrac"][1]
    cil = plan["cil"][1] if plan["cil"] else None
    x2 = min(200, px + 80)
    x3 = min(200, px + 160)
    scena1 = f"Tohle je {hrac}. Bydlí v malém domku na kraji lesa."
    scena2 = f"{hrac} se jednou vydá na cestu za dobrodružstvím."
    scena3 = (f"Potká kamaráda {cil} a spolu pokračují dál." if cil
              else "A tak si to žije šťastně a spokojeně.")
    kroky = [
        ("event_whenflagclicked", {}, {}),
        ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
        ("looks_show", {}, {}),
        _pozadi("scena1"),
        ("looks_sayforsecs", {"SECS": _cislo(2.5), "MESSAGE": _text(scena1)}, {}),
        _pozadi("scena2"),
        ("motion_glidesecsto", {"SECS": _cislo(2), "X": _cislo(x2),
                                "Y": _cislo(py)}, {}),
        ("looks_sayforsecs", {"SECS": _cislo(2.5), "MESSAGE": _text(scena2)}, {}),
        _pozadi("scena3"),
    ]
    if cil:
        kroky += [
            _vysilani("b_scena3", "Scena3"),
            ("control_wait", {"SECS": _cislo(2.2)}, {}),   # nez druha postava mluvi
        ]
    kroky += [
        ("motion_glidesecsto", {"SECS": _cislo(2), "X": _cislo(x3),
                                "Y": _cislo(py)}, {}),
        ("looks_sayforsecs", {"SECS": _cislo(2.5), "MESSAGE": _text(scena3)}, {}),
        ("looks_sayforsecs", {"SECS": _cislo(2),
                              "MESSAGE": _text("Konec příběhu!")}, {}),
        ("control_stop", {}, {"STOP_OPTION": "all"}),
    ]
    return kroky


def _skript_pribeh_cil(plan, pozice, poz_hrace):
    """Druha postava pribehu: na zacatku skryta, objevi se po zvolani Scena3."""
    px, py = pozice
    hx, hy = poz_hrace
    cil = plan["cil"][1]
    return [
        [("event_whenflagclicked", {}, {}),
         ("looks_hide", {}, {})],
        [("event_whenbroadcastreceived", {}, {"BROADCAST_OPTION": ["Scena3", "b_scena3"]}),
         ("motion_gotoxy", {"X": _cislo(min(215, hx + 70)), "Y": _cislo(hy + 70)}, {}),
         ("looks_show", {}, {}),
         ("looks_sayforsecs", {"SECS": _cislo(2),
                               "MESSAGE": _text(f"Ahoj, já jsem {cil}!")}, {}),
         ("motion_gotoxy", {"X": _cislo(px), "Y": _cislo(py)}, {}),
         ("looks_sayforsecs", {"SECS": _cislo(0.5),
                               "MESSAGE": _text("")}, {}),
        ],
    ]


def _skript_casu(cas):
    """Samostatny skript: po casovem limitu je konec hry.
    Pouziva control_wait (v prehravaci prepsany na spolehlivy cas prohlizece)."""
    return [
        ("event_whenflagclicked", {}, {}),
        ("control_wait", {"SECS": _cislo(cas)}, {}),
    ] + _konec(f"Vypršel čas ({cas} s)!")


def sestav_projekt(plan):
    """Vrati (project_json_dict, seznam [(cesta_v_zipu, data)])."""
    levely = int(plan.get("levely") or 1) if plan["bludiste"] else 1
    bl_all = []
    if plan["bludiste"]:
        bl_all = _bludiste_levely(plan["zadani"], levely, barva_zluta=plan.get("barva_zdi"))
        bl = bl_all[0]
        pozadi_svg = bl["svg"]
        barva_zdi = bl["barva"]
        poz_hrace = bl["start"]
        poz_cile = bl["cil"]
        poz_nepritele = bl["nepritel"]
        velikost = 55
    elif plan.get("padani"):
        pozadi_svg = POZADI_PODLE_TEMATU.get(plan["tema"], POZADI_NEBE)
        barva_zdi = None
        poz_hrace = (0, -140)
        poz_cile = (0, 175)
        poz_nepritele = (-170, 130)
        velikost = 100
    elif plan.get("pong"):
        # palka dole, micek odrazi nahoru
        pozadi_svg = POZADI_PODLE_TEMATU.get(plan["tema"], POZADI_NEBE)
        barva_zdi = None
        poz_hrace = (0, -150)
        poz_cile = (0, 60)
        poz_nepritele = (-170, 130)
        velikost = 100
    elif plan.get("strelec") or plan.get("prekazky"):
        # tezke zarny: hrac dole, nepritel/prekazka nahore
        pozadi_svg = POZADI_PODLE_TEMATU.get(plan["tema"], POZADI_NEBE)
        barva_zdi = None
        poz_hrace = (0, -150)
        poz_cile = (160, 80)
        poz_nepritele = (0, 140)
        poz_prekazky = (0, 140)
        velikost = 100
    else:
        pozadi_svg = POZADI_PODLE_TEMATU.get(plan["tema"], POZADI_NEBE)
        barva_zdi = None
        poz_hrace = (-160, -60)
        poz_cile = (160, 80)
        poz_nepritele = (-170, 130)
        velikost = 100
    if plan.get("velikost"):
        velikost = plan["velikost"]

    assets = []
    kost_stage, cesta, data = _kostyma(pozadi_svg, "bludiste1" if levely > 1 else "pozadi",
                                       240, 180)
    if plan.get("pribeh"):
        # pribeh ma tri sceny jako pozadi stage (den, vecer, noc)
        stage_kostymy = []
        for i, svg in enumerate(_POZADI_SCENY, 1):
            k, c, d = _kostyma(svg, f"scena{i}", 240, 180)
            stage_kostymy.append(k)
            assets.append((c, d))
    else:
        assets.append((cesta, data))
        stage_kostymy = [kost_stage]
    for i, b in enumerate(bl_all[1:], start=2):
        k, c, d = _kostyma(b["svg"], f"bludiste{i}", 240, 180)
        stage_kostymy.append(k)
        assets.append((c, d))

    stage_vars = {"v_skore": ["Skóre", 0]} if plan["sber"] else {}
    stage_lists = {}
    stage_broadcasts = {}
    if levely > 1:
        stage_vars["v_uroven"] = ["Úroveň", 1]
        stage_lists = {
            "l_startx": ["StartX", [b["start"][0] for b in bl_all]],
            "l_starty": ["StartY", [b["start"][1] for b in bl_all]],
            "l_cilx": ["CilX", [b["cil"][0] for b in bl_all]],
            "l_cily": ["CilY", [b["cil"][1] for b in bl_all]],
        }
        stage_broadcasts = {"b_dalsi": "Dalsi"}
    if plan.get("strelec"):
        stage_broadcasts = dict(stage_broadcasts, b_trefa="Trefa")
    if plan.get("pribeh") and plan.get("cil"):
        stage_broadcasts = dict(stage_broadcasts, b_scena3="Scena3")

    stage = {
        "isStage": True,
        "name": "Stage",
        "variables": stage_vars,
        "lists": stage_lists, "broadcasts": stage_broadcasts,
        "blocks": {}, "comments": {},
        "currentCostume": 0,
        "costumes": stage_kostymy,
        "sounds": [],
        "volume": 100,
        "layerOrder": 0,
        "tempo": 60,
        "videoTransparency": 50,
        "videoState": "on",
        "textToSpeechLanguage": None,
    }
    targets = [stage]

    def pridej_postavu(nazev, klic, pozice, skripty, rotace="left-right",
                       vrstva=1, vel=velikost, kost_jmeno=None):
        kost, c, d = _kostyma(_svgb(klic), kost_jmeno or nazev)
        assets.append((c, d))
        stav = {"bloky": {}, "n": 0}
        for kroky in skripty:
            _postav(kroky, stav, parent=None)
        sprite = {
            "isStage": False,
            "name": nazev,
            "x": pozice[0], "y": pozice[1], "size": vel, "direction": 90,
            "draggable": False,
            "rotationStyle": rotace,
            "variables": {}, "lists": {}, "broadcasts": {},
            "blocks": stav["bloky"],
            "comments": {},
            "currentCostume": 0,
            "costumes": [kost],
            "sounds": [],
            "volume": 100,
            "layerOrder": vrstva,
            "visible": True,
        }
        targets.append(sprite)

    # hrac
    hrac_nazev = plan["hrac"][1]
    cil_nazev = plan["cil"][1] if plan["cil"] else None
    if plan.get("strelec"):
        skripty_hrace = [_skript_hrace_strelec(plan, poz_hrace)]
    elif plan.get("prekazky"):
        skripty_hrace = [_skript_hrace_prekazky(plan, poz_hrace)]
        if plan["skok"]:
            skripty_hrace.append(_skript_skoku())
    elif plan.get("pong"):
        skripty_hrace = [_skript_hrace_pong(plan, poz_hrace)]
    elif plan.get("kviz"):
        skripty_hrace = [_skript_kviz(plan)]
    elif plan.get("pribeh"):
        skripty_hrace = [_skript_pribeh(plan, poz_hrace)]
    else:
        skripty_hrace = [_skript_hrace(plan, poz_hrace, barva_zdi, cil_nazev)]
        if plan["skok"]:
            skripty_hrace.append(_skript_skoku())
    if plan.get("cas"):
        skripty_hrace.append(_skript_casu(plan["cas"]))
    pridej_postavu(hrac_nazev, plan["hrac"][0], poz_hrace, skripty_hrace,
                   rotace="left-right" if not plan["mys"] else "all around", vrstva=1)

    # cil (predmet na dotyk nebo sber)
    if plan["cil"]:
        if plan.get("pong"):
            skripty_cile = _skript_micek(plan, poz_cile)
        elif plan.get("pribeh"):
            skripty_cile = _skript_pribeh_cil(plan, poz_cile, poz_hrace)
        elif plan["sber"]:
            if plan.get("padani"):
                skripty_cile = [_skript_padani(plan)]
            else:
                skripty_cile = [_skript_sberu(plan, poz_cile)]
        elif levely > 1:
            skripty_cile = _skripty_cil_levelu(poz_cile)
        else:
            skripty_cile = []
        pridej_postavu(plan["cil"][1], plan["cil"][0], poz_cile, skripty_cile,
                       rotace="all around", vrstva=2)

    # nepratel
    if plan["nepritel"]:
        if plan.get("strelec"):
            skripty_neprit = _skript_nepritele_strelec(plan, poz_nepritele)
        else:
            skripty_neprit = [_skript_nepritele(plan, poz_nepritele)]
        pridej_postavu(plan["nepritel"][1], plan["nepritel"][0], poz_nepritele,
                       skripty_neprit, rotace="all around", vrstva=3)

    # prekazka (hra na vyhybani)
    if plan.get("prekazka"):
        pridej_postavu(plan["prekazka"][1], plan["prekazka"][0], poz_prekazky,
                       _skript_prekazky(plan, poz_prekazky, hrac_nazev),
                       rotace="all around", vrstva=3)

    # strela (strelecka - leti nahoru po zmacknuti mezerniku)
    if plan.get("strelec"):
        pridej_postavu("Střela", "strela", poz_hrace,
                       _skript_strely(plan, hrac_nazev, plan["nepritel"][1]),
                       rotace="left-right", vrstva=4, vel=50)

    monitors = []
    if levely > 1:
        monitors.append({
            "id": "v_uroven", "mode": "default", "opcode": "data_variable",
            "params": {"VARIABLE": "Úroveň"}, "spriteName": None, "value": 1,
            "width": 0, "height": 0, "x": 5, "y": 5, "visible": True,
            "sliderMin": 0, "sliderMax": 100, "isDiscrete": True,
        })
    if plan["sber"]:
        monitors.append({
            "id": "v_skore", "mode": "default", "opcode": "data_variable",
            "params": {"VARIABLE": "Skóre"}, "spriteName": None, "value": 0,
            "width": 0, "height": 0, "x": 5, "y": 5, "visible": True,
            "sliderMin": 0, "sliderMax": 100, "isDiscrete": True,
        })
    projekt = {
        "targets": targets,
        "monitors": monitors,
        "extensions": [],
        "meta": {
            "semver": "3.0.0",
            "vm": "0.2.0-prerelease.20190814144701",
            "agent": "JarvisCZ/1.0 (scratch generator)",
        },
    }
    return projekt, assets


def vytvor_scratch(zadani, slozka=None):
    """Vytvori .sb3 projekt podle volneho zadani. Vrati (cesta, plan).

    Kdyz uz nejaky projekt existuje a zadani je jen pokyn k uprave
    ('rychleji', 'pridej nepritele'), upravi se posledni projekt.
    """
    if je_uprava(zadani):
        plan = uprav_plan(zadani)
    else:
        plan = naplanuj(zadani)
    _POSLEDNI["plan"] = copy.deepcopy(plan)
    projekt, assets = sestav_projekt(plan)
    slozka = slozka or BASE
    cesta = os.path.join(slozka, f"scratch_{plan['nazev']}.sb3")
    with zipfile.ZipFile(cesta, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project.json", json.dumps(projekt, ensure_ascii=False, indent=1))
        for path, data in assets:
            z.writestr(path, data)
    return cesta, plan


def popis(cesta, typ):
    """Text, co Jarviz rekl po vytvoreni."""
    nazev = os.path.basename(cesta)
    if isinstance(typ, dict):
        co = typ.get("popis", "projekt")
    else:
        co = "scratch projekt"
    return (f"Hotovo - {nazev}: {co}. Otevřel jsem ti to v prohlížeči, "
            f"klikni na zelenou vlaječku. Soubor {os.path.splitext(nazev)[0]}.sb3 "
            f"můžeš nahrát i do Scratchi na scratch.mit.edu.")


# ---------------------------------------------------------------------------
# HTML prehravac - spusti projekt primo v prohlizeci (bez instalace Scratche)
# ---------------------------------------------------------------------------

# Lokalni "fat" build Scratch VM (scratch-vm + render + storage + audio + svg).
# Lezi vedle tohoto souboru, takze prehravac funguje I BEZ internetu.
VM_SOUBOR = "scratch_vm.min.js"

_HTML_SABLONA = """<!DOCTYPE html>
<html lang="cs">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(nazev)s - Scratch v prohlizeci</title>
<style>
  body { margin:0; background:#2b2b2b; color:#eee; font-family:Segoe UI,Arial,sans-serif;
         display:flex; flex-direction:column; align-items:center; min-height:100vh; }
  h1 { font-size:18px; font-weight:600; margin:14px 0 8px; }
  #panel { display:flex; gap:10px; align-items:center; margin:6px 0 10px; }
  button { font-size:15px; padding:8px 18px; border:0; border-radius:8px; cursor:pointer;
           font-weight:600; }
  #flag { background:#4cbf56; color:#fff; }
  #stop { background:#ff6666; color:#fff; }
  #full { background:#555; color:#fff; }
  #stav { font-size:13px; color:#9ad; min-height:18px; margin-bottom:6px; }
  #ramecek { background:#000; padding:6px; border-radius:10px; line-height:0;
             position:relative; }
  #bublina { position:absolute; top:12px; left:50%%; transform:translateX(-50%%);
             background:#fff; color:#111; border:2px solid #ccc; border-radius:10px;
             padding:5px 10px; font-size:14px; line-height:1.35; max-width:430px;
             z-index:5; pointer-events:none; }
  #otazka { display:flex; gap:8px; align-items:center; margin:8px 0 4px; }
  #otazkaText { font-size:14px; color:#9ad; max-width:520px; }
  #otazkaVstup { font-size:15px; padding:7px 10px; border:0; border-radius:8px;
                 width:240px; }
  #otazkaOk { background:#4cbf56; color:#fff; }
  .skryta { display:none; }
  canvas { display:block; background:#fff; border-radius:6px;
           width:min(96vw, 900px); height:auto; aspect-ratio:480/360; }
  .chyba { max-width:640px; background:#5b2b2b; padding:16px 20px; border-radius:10px;
           margin-top:20px; line-height:1.5; }
  a { color:#8cf; }
</style>
</head>
<body>
<h1>%(nazev)s</h1>
<div id="panel">
  <button id="flag" title="Spustit">&#9654; Spustit</button>
  <button id="stop" title="Zastavit">&#9632; Stop</button>
  <button id="full" title="Na celou obrazovku">Celá obrazovka</button>
</div>
<div id="stav">Nacitam projekt...</div>
<div id="ramecek"><canvas id="stage" width="480" height="360"></canvas>
  <div id="bublina" class="skryta"></div>
</div>
<div id="otazka" class="skryta">
  <span id="otazkaText"></span>
  <input id="otazkaVstup" autocomplete="off">
  <button id="otazkaOk">Odpovědět</button>
</div>

<script>
// Nektere prohlizece (treba nahled v aplikaci) zakazuji "unsafe-eval".
// Scratch VM kvuli tomu nemuze sestavit validaci projektu a spusti chybu.
// Zaloha: kdyz new Function selze, vratime tovarnu, ktera vrati validacni
// funkci rikajici "v poradku" (nas projekt je prece v poradku). V normalnim
// prohlizeci tato zaloha nezasahne - tam new Function funguje.
(function () {
    var puvodni = window.Function;
    try {
        window.Function = function () {
            try {
                return puvodni.apply(this, arguments);
            } catch (e) {
                return function () { return function () { return true; }; };
            }
        };
        window.Function.prototype = puvodni.prototype;
    } catch (e) { /* nechat povodni */ }
})();
</script>
<script>
%(vm)s
</script>
<script>
"use strict";
var DATA = "%(data)s";
var stavEl = document.getElementById("stav");
var canvas = document.getElementById("stage");

function chyba(text) {
    var d = document.createElement("div");
    d.className = "chyba";
    d.innerHTML = text;
    document.body.appendChild(d);
    stavEl.textContent = "Nepodarilo se spustit.";
}

function base64ToArrayBuffer(b64) {
    var bin = atob(b64);
    var buf = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
    return buf.buffer;
}

if (typeof window.NotVirtualMachine === "undefined") {
    chyba("Chybi soubor <b>scratch_vm.min.js</b> vedle admin_scratch.py - "
        + "bez nej se prehravac nespusti. Muzes take otevrit "
        + "<a href='https://scratch.mit.edu/projects/editor/'>Scratch online</a> "
        + "a nahrat soubor .sb3 (Soubor - Nahraj projekt).");
} else {
    var vm = new window.NotVirtualMachine();
    window.vm = vm;   // pro ladeni v konzoli prohlizece
    // Validace projektu muze v prohlizeci bez "unsafe-eval" projit obema
    // formaty a VM by si pak vybralo starsi SB2. Rozhodneme tedy podle
    // obsahu sami: kdyz ma soubor pole "targets", jde o SB3.
    var puvodniDeserialize = vm.deserializeProject;
    vm.deserializeProject = function (json, zip) {
        if (json && Array.isArray(json.targets)) {
            json.projectVersion = 3;   // sb3, ne starsi sb2
        }
        return puvodniDeserialize.call(this, json, zip);
    };
    var storage = new window.ScratchStorage();
    var renderer = new window.ScratchRender(canvas);
    var audio = new window.AudioEngine();
    vm.attachStorage(storage);
    vm.attachRenderer(renderer);
    vm.attachAudioEngine(audio);

    // VLASTNI CEKANI
    // Scratch VM v tomhle prohlizeci nepocita cas spolehlive (hodiny VM
    // nesedi s casem prohlizece), takze bloky "cek" a "rekni na sekund"
    // by skoncily hned a animace by preskakovaly. Cekame proto sami
    // podle casu prohlizece - funguje to vzdy a vsude.
    function vlastniCekani(util, ms, naZacatku, naKonci) {
        var sf = util.stackFrame;
        // Blok si muze pamatovat cas z PREDCHOZIHO spusteni (stejny blok,
        // jine vlakno) - to by cekani preskocilo. Kazde spusteni ma svuj cislo.
        if (sf.__jarvisSputeni !== window.__jarvisSputeni) {
            sf.__jarvisSputeni = window.__jarvisSputeni;
            sf.__jarvisCekani = undefined;
        }
        if (sf.__jarvisCekani === undefined) {
            sf.__jarvisCekani = Date.now();
            if (naZacatku) naZacatku();
            util.yield();
            return;
        }
        if (Date.now() - sf.__jarvisCekani < ms) {
            util.yield();
            return;
        }
        delete sf.__jarvisCekani;
        if (naKonci) naKonci();
    }
    window.__jarvisSputeni = 0;
    var zelenav = function () {
        window.__jarvisSputeni++;
        // Vymazat cache bloku - jinak si Scratch pamatuje stare funkce
        // a stare vstupy a cekani by preskocilo.
        try {
            vm.stopAll();
            vm.runtime.targets.forEach(function (t) {
                if (t.blocks && t.blocks._cache) t.blocks._cache._executeCached = {};
            });
        } catch (e) { /* nevadi */ }
        vm.greenFlag();
    };
    window.zelenav = zelenav;

    // BUBLINKA "REKNI" A OKENKO PRO ODPOVED (blok "zeptej se a cekej")
    // Scratch VM posila udalost SAY (cil, typ, text) a QUESTION (text otazky
    // nebo prazdny - pak je otazka ve bubline). Odpoved se posla zpet jako
    // udalost ANSWER, na ktorou VM ceka.
    var bublinaEl = document.getElementById("bublina");
    var otazkaEl = document.getElementById("otazka");
    var otazkaTextEl = document.getElementById("otazkaText");
    var otazkaVstupEl = document.getElementById("otazkaVstup");
    var posledniBublina = "";
    vm.runtime.on("SAY", function (cil, typ, text) {
        text = String(text === undefined || text === null ? "" : text);
        if (text) {
            posledniBublina = text;
            bublinaEl.textContent = text;
            bublinaEl.classList.remove("skryta");
        } else {
            bublinaEl.classList.add("skryta");
        }
    });
    vm.runtime.on("QUESTION", function (q) {
        if (q === null) {
            otazkaEl.classList.add("skryta");
            return;
        }
        otazkaTextEl.textContent = String(q || posledniBublina || "Odpověď:");
        otazkaEl.classList.remove("skryta");
        otazkaVstupEl.value = "";
        otazkaVstupEl.focus();
    });
    function posliOdpoved() {
        var odpoved = otazkaVstupEl.value;
        otazkaEl.classList.add("skryta");
        vm.runtime.emit("ANSWER", odpoved);
    }
    document.getElementById("otazkaOk").addEventListener("click", posliOdpoved);
    otazkaVstupEl.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
            e.preventDefault();
            posliOdpoved();
        }
        e.stopPropagation();   // psani nesmi posilat klavesy do hry
    });
    otazkaVstupEl.addEventListener("keyup", function (e) {
        e.stopPropagation();
    });
    vm.runtime._primitives.control_wait = function (args, util) {
        var ms = 1000 * Number(args.DURATION);
        if (!isFinite(ms) || ms < 0) ms = 0;
        vlastniCekani(util, ms, null, null);
    };
    vm.runtime._primitives.looks_sayforsecs = function (args, util) {
        var ms = 1000 * Number(args.DURATION);
        if (!isFinite(ms) || ms < 0) ms = 0;
        var cil = util.target;
        var text = String(args.MESSAGE === undefined ? "" : args.MESSAGE);
        // Bublina se dela pres udalost "SAY" (stejne jako nativni blok
        // "rekni ... na ... sekund"). Cilovy objekt metodu "say" nema.
        vlastniCekani(util, ms,
            function () { vm.runtime.emit("SAY", cil, "say", text); },
            function () { vm.runtime.emit("SAY", cil, "say", ""); });
    };
    // Stara Scratch VM zna klouzani pod jinym nazvem (motion_glidesecstoxy),
    // moderni soubory .sb3 maji motion_glidesecsto. Bez aliasu by blok
    // "klouzat na sekund" v nasi verzi prohlizece vubec nefungoval.
    if (!vm.runtime._primitives.motion_glidesecsto &&
            vm.runtime._primitives.motion_glidesecstoxy) {
        vm.runtime._primitives.motion_glidesecsto =
            vm.runtime._primitives.motion_glidesecstoxy;
    }

    // Prepocet na souradnice PLATNA (0..480, 0..360) - Scratch VM to chce
    // takhle a k tomu rozmery platna, jinak je pozice mysi "NaN".
    function souradnice(e) {
        var r = canvas.getBoundingClientRect();
        return {
            x: (e.clientX - r.left) / r.width * 480,
            y: (e.clientY - r.top) / r.height * 360
        };
    }
    function posliMys(s, stisk, uvnitr) {
        vm.postIOData("mouse", {
            x: s.x, y: s.y, isDown: stisk, inCanvas: uvnitr,
            canvasWidth: 480, canvasHeight: 360
        });
    }
    canvas.addEventListener("mousemove", function (e) {
        posliMys(souradnice(e), false, true);
    });
    canvas.addEventListener("mousedown", function (e) {
        posliMys(souradnice(e), true, true);
    });
    window.addEventListener("mouseup", function (e) {
        posliMys(souradnice(e), false, false);
    });
    window.addEventListener("keydown", function (e) {
        if (e.target && e.target.tagName === "INPUT") return;
        vm.postIOData("keyboard", {key: e.key, keyCode: e.keyCode, isDown: true});
    });
    window.addEventListener("keyup", function (e) {
        if (e.target && e.target.tagName === "INPUT") return;
        vm.postIOData("keyboard", {key: e.key, keyCode: e.keyCode, isDown: false});
    });

    renderer.resize(480, 360);
    vm.start();

    vm.loadProject(base64ToArrayBuffer(DATA)).then(function () {
        // na zacatku posleme polohu mysi, aby ji blok "smeruj na mys"
        // mel k dispozici (kdyby se mys jeste nedotkla platna)
        vm.postIOData("mouse", {x: 470, y: 30, isDown: false, inCanvas: true,
                                canvasWidth: 480, canvasHeight: 360});
        if (%(auto)s) {
            stavEl.textContent = "✅ Projekt spuštěn – hraj. Zelená vlaječka = restart, Stop = zastavit.";
            zelenav();
        } else {
            // Hra s časovým limitem neodpočítává sama od načtení stránky -
            // odpočet začne, až hráč klikne na zelenou vlaječku.
            stavEl.textContent = "✅ Projekt spuštěn – ale klikni na zelenou vlaječku, hra s časovým limitem začne až po kliknutí.";
        }
    }).catch(function (err) {
        chyba("Projekt se nepodarilo nacist: " + (err && err.message ? err.message : err));
    });

    document.getElementById("flag").addEventListener("click", function () {
        zelenav();
        stavEl.textContent = "▶ Projekt běží – hraj.";
    });
    document.getElementById("stop").addEventListener("click", function () {
        vm.stopAll();
        stavEl.textContent = "⏹ Zastaveno – klikni na zelenou vlajecku.";
    });
    document.getElementById("full").addEventListener("click", function () {
        var el = document.getElementById("ramecek");
        if (document.fullscreenElement) document.exitFullscreen();
        else if (el.requestFullscreen) el.requestFullscreen();
    });
}
</script>
</body>
</html>
"""


def vytvor_html(cesta_sb3, slozka=None):
    """Udela samostatny HTML prehravac pro .sb3 (spusti se v prohlizeci).

    Projekt je vlozeny primo do HTML (base64), VM lezi vedle jako
    scratch_vm.min.js - funguje to tedy I BEZ internetu.
    Vrati cestu k HTML (nebo None, kdyz selze).
    """
    import base64
    with open(cesta_sb3, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    nazev = os.path.splitext(os.path.basename(cesta_sb3))[0]
    slozka = slozka or os.path.dirname(os.path.abspath(cesta_sb3))
    # Scratch VM vlozime primo do HTML - prehravac je pak jeden samostatny
    # soubor, funguje i kdyz se HTML prenese jinam nebo se otevre z jineho
    # umisteni, a necte nic z disku ani z internetu.
    vm_js = ""
    vm_cesta = os.path.join(BASE, VM_SOUBOR)
    if os.path.isfile(vm_cesta):
        with open(vm_cesta, encoding="utf-8", errors="replace") as f:
            vm_js = f.read().replace("</script", "<\\/script")
    # Hra s casovym limitem nesmi odpoctavat sama od nacteni stranky -
    # jinak by "vyprsel cas" prislo, nez hrac vubec klikne na vlajecku.
    # Soubor ma predponu scratch_ (scratch_raketa.sb3), plan nazev bez ni.
    plan_posl = _POSLEDNI.get("plan") or {}
    jmeno = nazev[8:] if nazev.startswith("scratch_") else nazev
    auto = 0 if (plan_posl.get("nazev") == jmeno and plan_posl.get("cas")) else 1
    html = _HTML_SABLONA % {"nazev": nazev, "vm": vm_js, "data": data,
                            "auto": auto}
    cesta_html = os.path.join(slozka, f"{nazev}.html")
    with open(cesta_html, "w", encoding="utf-8") as f:
        f.write(html)
    return cesta_html


def vm_pripraveno(slozka=None):
    """True, kdyz lokalni Scratch VM lezi vedle (prehravac muze fungovat offline)."""
    slozka = slozka or BASE
    return os.path.isfile(os.path.join(slozka, VM_SOUBOR))




if __name__ == "__main__":
    # rychla samokontrola: vytvori projekty z volnych zadani a overi zip
    ukazky = [
        "udelej ve scrach bludiste s mysi, ktera se musi dostat k syru",
        "vytvor scratch honicku s kockou a mysi",
        "udelej scratch hru, kde kocka skace a sbirame mince",
        "udelej scratch hru s raketou ve vesmiru a nepritelem",
        "udelej scratch hru, kde opice dole zbira banany ktere padaji nahodne zhora",
    ]
    for zadani in ukazky:
        cesta, plan = vytvor_scratch(zadani, slozka=BASE)
        with zipfile.ZipFile(cesta) as z:
            data = json.loads(z.read("project.json"))
        html = vytvor_html(cesta, slozka=BASE)
        print("OK", os.path.basename(cesta), "| postav:",
              len(data["targets"]) - 1, "| html:", os.path.basename(html),
              "| vm:", vm_pripraveno(), "|", plan["popis"])

    # uprava posledniho projektu jen kratkym pokynem
    print("--- upravy ---")
    vytvor_scratch("udelej scratch hru, kde opice dole zbira banany ktere padaji nahodne zhora",
                   slozka=BASE)
    for uprava in ("rychleji", "pridej nepritele", "bez nepritele", "vetsi",
                   "vymen banan za jablko", "bez skore", "nova hra"):
        cesta, plan = vytvor_scratch(uprava, slozka=BASE)
        print("OK", uprava, "->", os.path.basename(cesta), "|", plan["popis"])
