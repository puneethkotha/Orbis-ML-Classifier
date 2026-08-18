"""Stage 1: deterministic, transparent rule engine.

Ported verbatim (logic-preserving) from entity_classifier_v2/01_stage1_rules.py,
with two changes:

  1. classify_rule now returns (category, score, provenance) so an exact suffix
     match (score 1.0) is never conflated with a heuristic mid-string or title
     match (score < 1.0). See PROVENANCE_* constants.
  2. No file I/O and no hardcoded paths live here. This module is pure functions
     over strings, which makes every keyword/suffix/prefix list unit-testable.

Priority order (highest first): government, family_firm, company, individual.
"""

from __future__ import annotations

import re

# Provenance tags distinguish an exact legal-form match from a softer heuristic.
PROVENANCE_RULE_EXACT = "rule_exact"       # unambiguous suffix/keyword/prefix, score 1.0
PROVENANCE_RULE_HEURISTIC = "rule_heuristic"  # mid-string / title / sector word, score < 1.0
PROVENANCE_NONE = ""

# ---------------------------------------------------------------------------
# KEYWORD LISTS (all uppercase; names are uppercased before matching)
# ---------------------------------------------------------------------------

GOVERNMENT_KEYWORDS = [
    # English
    "MINISTRY", "MINISTER", "DEPARTMENT OF", "DEPT OF", "GOVERNMENT OF",
    "GOVERNMENT-", "GOVT OF", "STATE OF", "REPUBLIC OF", "FEDERAL",
    "AUTHORITY", "AUTHORITIES", "AGENCY", "BUREAU", "COMMISSION",
    "MUNICIPALITY", "MUNICIPAL", "CITY OF", "TOWN OF", "COUNTY OF",
    "DISTRICT OF", "PROVINCE OF", "PREFECTURE",
    "TREASURY", "PARLIAMENT", "SENATE", "CONGRESS",
    "CENTRAL BANK", "RESERVE BANK", "NATIONAL BANK",
    "BANCO CENTRAL", "BANQUE CENTRALE", "ZENTRALBANK",
    "PUBLIC SERVICE", "PUBLIC SECTOR",
    "ARMED FORCES", "ROYAL AIR FORCE", "ROYAL NAVY",
    "POLICE", "TRIBUNAL",
    # Spanish / Portuguese
    "MINISTERIO DE", "GOBIERNO DE", "ESTADO DE", "REPUBLICA DE",
    "CAMARA DE", "SECRETARIA DE", "MUNICIPIO DE", "PREFEITURA",
    "GOVERNO DE", "SERVICO DE",
    # French
    "MINISTERE DE", "REPUBLIQUE DE", "GOUVERNEMENT DE",
    "MAIRIE DE", "COMMUNE DE", "PREFECTURE DE",
    # German
    "BUNDESMINISTERIUM", "LANDESREGIERUNG", "STADTGEMEINDE",
    "BUNDESTAG", "BUNDESRAT",
    # Arabic transliteration
    "WIZARAT", "BALADIYA", "HUKUMAT",
    "HAYA ", "DIWAN ", "AMANA ", "MAJLIS ", "SANDUK ",
    # Russian / Slavic (transliterated)
    "MINISTERSTVO", "FEDERALNAYA SLUZHBA", "FEDERALNOYE AGENTSTVO",
    "GOSUDARSTVENNAYA KORPORATSIYA", "OBLASTNAYA ADMINISTRATSIYA",
    "NADZOR", "PROKURATURA",
    # German additions
    "BUNDESAMT", "BUNDESANSTALT", "STAATSMINISTERIUM",
    "STADTWERKE", "BUNDESBETRIEB", "GEMEINDEVERWALTUNG",
    # French additions
    "AGENCE NATIONALE", "AGENCE REGIONALE",
    "CAISSE NATIONALE", "CAISSE REGIONALE",
    "REGIE AUTONOME", "CONSEIL REGIONAL", "CONSEIL DEPARTEMENTAL",
    # Italian
    "MINISTERO DELL", "MINISTERO DEL", "COMUNE DI", "PREFETTURA DI",
    "REGIONE ", "AGENZIA DELLE", "AGENZIA NAZIONALE",
    # Dutch
    "MINISTERIE VAN", "RIJKSDIENST", "GEMEENTE ", "PROVINCIE ",
    # Polish
    "MINISTERSTWO ", "URZAD ", "URZAD MARSZALKOWSKI",
    "AGENCJA NARODOWA", "INSPEKCJA ",
    # South / Southeast Asian
    "PEMDA", "PEMKOT", "PEMPROV",
    # LatAm additions
    "SECRETARIA DE", "SECRETARIA DE ESTADO",
    "EMPRESA DEL ESTADO", "EMPRESA PUBLICA", "EMPRESA ESTATAL",
    "CONTRALORIA", "PROCURADURIA", "FISCALIA GENERAL",
    "ALCALDIA DE", "GOBERNACION DE", "INTENDENCIA",
    "SUPERINTENDENCIA DE", "AUTARQUIA",
    # Generic additions
    "COMMUNE", "OBLAST", "WILAYA", "AYUNTAMIENTO",
    "GOUVERNORAT", "MUNICIPALIDAD", "CONSELHO MUNICIPAL",
    "DIPUTACION", "CONSEJO DE", "JUNTA DE", "ADMINISTRACION DE",
]

FAMILY_FIRM_KEYWORDS = [
    "& SONS", "AND SONS", "& SON ", "AND SON ",
    "& BROTHERS", "AND BROTHERS", "& BROTHER", "AND BROTHER",
    "& DAUGHTERS", "AND DAUGHTERS",
    "& SISTERS", "AND SISTERS",
    "& PARTNER", "AND PARTNER",
    "& CO ", "& CO.", "AND CO ",
    "FAMILY HOLDINGS", "FAMILY ENTERPRISES", "FAMILY TRUST",
    "FAMILY INVESTMENTS", "FAMILY GROUP",
    # Spanish / Portuguese
    "HERMANOS", "HNOS", "E HIJOS", "E HIJO",
    "FAMILIA ", "IRMÃOS", "IRMAOS",
    # French
    "ET FILS", "ET FRERES", "FRERES", "FAMILLE",
    # Italian
    "E FIGLI", "E FRATELLI", "FRATELLI", "FAMIGLIA",
    # German
    "GESCHWISTER", "GEBRÜDER", "GEBRUEDER",
    # Arabic transliteration
    "AL IKHWAN", "WA ABNAUH", "AL ABNA",
    # Dutch
    "& DOCHTER", "EN ZONEN", "& ZONEN", "GEBROEDERS",
    # German
    "EN FILS", "ET FILLES", "UND SOHNE", "UND SÖHNE", "UND SOEHNE",
    "& SOEHNE", "& SOHNE",
    # Polish / Slavic
    "I SYNOWIE", "I BRACIA",
    # Spanish
    "Y HIJOS", "Y HERMANOS",
    # Arabic
    "WA ABNA", "WA AWLAD",
    # Turkish
    "KARDESLER", "VE OGULLARI", "OGULLARI", "VE KARDESLER",
    # Portuguese
    "E FILHOS", " FILHOS", "E IRMAOS",
    # Italian additions
    "DI FAMIGLIA", "& FIGLIO",
    # Modern English variants
    "FAMILY OFFICE", "FAMILY PARTNERSHIP",
]

# Legal entity suffixes -- order matters: longer/more-specific first.
COMPANY_SUFFIXES = [
    # English / International
    " LIMITED LIABILITY COMPANY", " PUBLIC LIMITED COMPANY",
    " PRIVATE LIMITED COMPANY", " JOINT STOCK COMPANY",
    " UNLIMITED COMPANY",
    " INCORPORATED", " CORPORATION",
    " HOLDINGS LIMITED", " HOLDING LIMITED",
    " HOLDINGS LTD", " HOLDING LTD",
    " HOLDINGS PLC", " HOLDING PLC",
    " HOLDINGS INC", " HOLDING INC",
    " HOLDINGS LLC", " HOLDING LLC",
    " INVESTMENTS LIMITED", " INVESTMENT LIMITED",
    " ENTERPRISES LIMITED", " ENTERPRISE LIMITED",
    " INTERNATIONAL LIMITED", " INTERNATIONAL LTD",
    " PROPERTIES LIMITED", " PROPERTY LIMITED",
    " RESOURCES LIMITED", " RESOURCE LIMITED",
    " SERVICES LIMITED", " SERVICE LIMITED",
    " VENTURES LIMITED", " VENTURE LIMITED",
    " TECHNOLOGIES LIMITED", " TECHNOLOGY LIMITED",
    " INDUSTRIES LIMITED", " INDUSTRY LIMITED",
    " COMPANY LIMITED", " COMPANY LTD",
    " COMPANY INC", " COMPANY LLC",
    " PVT LTD", " PVT. LTD", " PVT. LTD.",
    " PRIVATE LTD", " PRIVATE LIMITED",
    " (PVT) LIMITED", " (PTY) LIMITED",
    " (PTY) LTD", " (PROPRIETARY) LIMITED",
    " PTE LTD", " PTE. LTD", " PTE. LTD.",
    " SDN BHD", " SDN. BHD.", " BHD",
    " LIMITED", " LTD", " LTD.",
    " INC", " INC.", " CORP", " CORP.",
    " LLC", " L.L.C.", " LLP", " L.L.P.",
    " PLC", " P.L.C.",
    " PLC,", " LTD,",
    # European
    " GMBH", " G.M.B.H.", " GMBH & CO KG", " GMBH & CO. KG",
    " AG", " A.G.",
    " KG", " K.G.", " OHG", " O.H.G.", " GBR",
    " SA", " S.A.", " SAS", " S.A.S.",
    " SARL", " S.A.R.L.", " SARLU",
    " SNC", " S.N.C.", " SCS", " SCA",
    " SRL", " S.R.L.", " SRLS",
    " SPA", " S.P.A.",
    " NV", " N.V.", " BV", " B.V.", " VBA", " VOF",
    " AS", " A/S", " OY", " AB", " OYJ",
    " APS", " A/PS", " IS", " ANS",
    " SP ZOO", " SP. Z O.O.", " SPOLKA",
    " KFT", " ZRT", " RT", " BT", " KKT",
    " SRO", " S.R.O.", " AS.", " A.S.",
    " SE", " SCE", " SCR", " SCRL",
    " GIE", " EURL", " SELARL",
    # Latin America
    " LTDA", " LTDA.", " S DE RL", " S.A. DE C.V.", " S.A.S.",
    " CIA LTDA", " CIA.", " CIA",
    " SA DE CV", " SC DE RL DE CV",
    # Africa / Middle East
    " ET CIE", " ET ASSOCIES",
    " SAOG", " SAOC", " SOAG",
    " WLL", " W.L.L.", " BSC", " B.S.C.",
    " PSC", " P.S.C.", " KSCC", " KPSC",
    " LLC FZ", " FZ LLC", " FZ-LLC", " FZCO", " FZE",
    # South/East Asia
    " PVT", " LBG", " CLG",
    # Russian (transliterated in Latin script)
    " OOO", " PAO", " ZAO", " PJSC",
    # Baltic states
    " OOU", " SIA", " UAB", " AB ",
    # Turkish
    " A.S.", " LTD STI", " LTD. STI.",
    # Kazakhstan / Ukraine
    " TOO", " TOV",
    # German additions
    " UG", " E.G.", " KGAA",
    # Bulgarian / Serbian / Croatian / Slovenian
    " OOD", " DOO", " D.O.O.", " DD", " D.D.", " JDOO",
    # Greek (Latin transliteration)
    " EPE", " IKE", " AE ",
    # Icelandic
    " EHF", " HF ",
    # Estonian
    " OU", " MTU", " TU ",
    # Vietnamese
    " CTY TNHH", " CTY CP", " DNTN",
    # Japanese (Latin romanization)
    " KK", " GK", " K.K.", " G.K.",
    # South Africa
    " SOC LTD", " NPC",
    # Israel
    " BM", " B.M.",
    # Misc
    " CO LTD", " CO., LTD", " CO., LTD.",
    " CO LTD.", " CO, LTD",
    " & CO", " & CO.",
    " TRUST", " FOUNDATION", " STIFTUNG",
    " HOLDING", " HOLDINGS",
    " GROUP", " GRUPPE",
    " FUND", " FONDS",
    " BANK", " BANCO", " BANQUE", " BANCA", " BANKA",
    " INSURANCE", " ASSURANCE", " ASSURANCES",
]

# Personal titles -- strong signal for INDIVIDUAL.
INDIVIDUAL_TITLES = [
    r"\bMR\.?\b", r"\bMRS\.?\b", r"\bMS\.?\b", r"\bMISS\b",
    r"\bDR\.?\b", r"\bPROF\.?\b", r"\bSIR\b", r"\bLADY\b",
    r"\bLORD\b", r"\bHON\.?\b", r"\bREV\.?\b",
    r"\bSHEIKH\b", r"\bSHAIKH\b", r"\bDATO\'?\b", r"\bDATUK\b",
    r"\bTAN SRI\b", r"\bTUN\b",
    r"\bHAJI\b", r"\bHAJJA\b", r"\bAL HAJ\b",
    r"\bBIN\b", r"\bBINT\b", r"\bIBN\b",
    r"\bVAN DEN\b", r"\bVAN DER\b", r"\bVAN DE\b",
    r"\bDE LA\b", r"\bDEL\b",
    r"\bVON\b", r"\bZU\b",
    r"\bSYED\b", r"\bSAYYED\b", r"\bKHAN\b",
    # Arabic person signals
    r"\bABDUL\b", r"\bABDEL\b", r"\bABD AL\b", r"\bABU\b", r"\bUMM\b",
    r"\bAL HAJ\b", r"\bAL-HAJ\b",
    # South Asian (son of / daughter of)
    r"\bS/O\b", r"\bD/O\b", r"\bW/O\b",
    # South Asian titles
    r"\bHAFIZ\b", r"\bMAULANA\b", r"\bMAULVI\b",
    r"\bRAO\b", r"\bCHAUDHRY\b",
    # Malaysian / Indonesian
    r"\bENCIK\b", r"\bPUAN\b", r"\bCIK\b",
    # Russian patronymic patterns
    r"\w+OVICH\b", r"\w+EVICH\b", r"\w+OVNA\b", r"\w+EVNA\b",
]
INDIVIDUAL_TITLE_RE = re.compile("|".join(INDIVIDUAL_TITLES))

COMPANY_SUFFIXES_UPPER = [s.upper() for s in COMPANY_SUFFIXES]

# Prefix forms: some jurisdictions place the legal form first.
# e.g. "OOO ALABUGA", "PT PERTAMINA", "TOV NAFTOGAZ", "UAB COMPANY".
COMPANY_PREFIXES = [
    # Russian
    "OOO ", "PAO ", "AO ", "ZAO ", "OAO ", "RAO ",
    "FGUP ", "GUP ", "MUP ", "ANO ", "UK ",
    # Ukrainian
    "TOV ", "PAT ", "PRAT ", "DP ", "KP ", "PP ",
    "VAT ", "ZAT ",
    # Belarusian
    "UP ", "CHUP ", "RUP ", "KUP ",
    # Kazakh
    "TOO ",
    # Baltic states (Lithuanian UAB, Latvian SIA appear as prefix in source data)
    "UAB ", "SIA ",
    # Indonesian (prefix form)
    "PT ", "CV ",
    # Korean (romanized prefix)
    "CHUSIK HOESA ", "YUHAN HOESA ",
    # Japanese prefix (rare)
    "KK ", "GK ",
    # Chinese SOE signal
    "CHINA ", "ZHONGGUO ",
]
COMPANY_PREFIXES_UPPER = [p.upper() for p in COMPANY_PREFIXES]

# Asian company sector words -- company signals in transliterated names.
ASIAN_COMPANY_KEYWORDS = [
    # Chinese (pinyin)
    "JITUAN", "YOUXIAN GONGSI", "GONGSI", "MAOYI",
    "TOUZI", "FAZHAN", "JIANSHE", "KEJI", "GONGCHENG",
    "YINHANG", "BAOXIAN", "NENGYUAN", "ZIYUAN",
    # Japanese (romaji)
    "KABUSHIKI KAISHA", "KAISHA", "SHOJI", "SANGYO",
    "KOGYO", "DENKI", "JIDOSHA", "SEISAKUSHO",
    "HOLDINGS K.K.", "TOSHI", "BOEKI",
    # Korean (romanized)
    "HOESA", "JUSIK",
    # Vietnamese
    "CONG TY", "CONG NGHIEP", "THUONG MAI",
    # Indonesian / Malay
    "PERDAGANGAN", "PERUSAHAAN", "INDUSTRI", "PERTAMBANGAN",
]
ASIAN_COMPANY_KW_UPPER = [k.upper() for k in ASIAN_COMPANY_KEYWORDS]

# Government SOE prefixes (Russian state enterprises).
GOVT_SOE_PREFIXES = [
    "FGUP ", "GUP ", "MUP ", "RUP ", "KUP ",
    "FGKU ", "FGBOU ",
]
GOVT_SOE_PREFIXES_UPPER = [p.upper() for p in GOVT_SOE_PREFIXES]


def normalize(name: str) -> str:
    return str(name).upper().strip()


def classify_rule(name: str) -> tuple[str, float, str]:
    """Classify a single name by rules.

    Returns (category, score, provenance). category is "" if no rule matched.
    provenance is PROVENANCE_RULE_EXACT for unambiguous legal-form matches
    (score 1.0) and PROVENANCE_RULE_HEURISTIC for softer matches (score < 1.0):
    these scores are assigned heuristics, NOT calibrated probabilities, and are
    tagged so they are never confused with the ML model's calibrated confidence.
    """
    n = normalize(name)

    # 1. GOVERNMENT (highest priority)
    for kw in GOVERNMENT_KEYWORDS:
        if kw in n:
            return "government", 1.0, PROVENANCE_RULE_EXACT

    # 2. FAMILY FIRM
    for kw in FAMILY_FIRM_KEYWORDS:
        if kw in n:
            return "family_firm", 1.0, PROVENANCE_RULE_EXACT

    # 2b. GOVERNMENT SOE prefixes (FGUP, GUP, MUP, ...)
    for pfx in GOVT_SOE_PREFIXES_UPPER:
        if n.startswith(pfx):
            return "government", 1.0, PROVENANCE_RULE_EXACT

    # 3. COMPANY -- prefix forms (OOO, PAO, PT, TOV, UAB, SIA, ...) before suffixes
    for pfx in COMPANY_PREFIXES_UPPER:
        if n.startswith(pfx) and len(n) > len(pfx):
            return "company", 1.0, PROVENANCE_RULE_EXACT

    # 3b. COMPANY -- Asian sector keywords in transliterated names (heuristic)
    for kw in ASIAN_COMPANY_KW_UPPER:
        if kw in n:
            return "company", 0.97, PROVENANCE_RULE_HEURISTIC

    # 3c. COMPANY -- suffixes (endswith exact, or mid-string heuristic)
    for sfx_u in COMPANY_SUFFIXES_UPPER:
        if n.endswith(sfx_u):
            return "company", 1.0, PROVENANCE_RULE_EXACT
        if sfx_u + "," in n or sfx_u + "." in n:
            return "company", 1.0, PROVENANCE_RULE_EXACT
        if re.search(re.escape(sfx_u) + r"[\s,;(]", n):
            return "company", 0.97, PROVENANCE_RULE_HEURISTIC

    # 4. INDIVIDUAL -- personal title (heuristic)
    if INDIVIDUAL_TITLE_RE.search(n):
        return "individual", 0.92, PROVENANCE_RULE_HEURISTIC

    return "", 0.0, PROVENANCE_NONE
