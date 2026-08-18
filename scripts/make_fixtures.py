"""Generate the small SYNTHETIC fixture shipped with the repo.

Every row here is hand-authored fake data. It contains NO real personal names
and NO rows from the private dataset. Its only jobs are to exercise the rule
engine + ML + conformal layer in tests, and to let the demo run on a fresh clone.

The real human gold labels (train_gold.csv / val_gold.csv / test_gold.csv) live
outside this repo and are pointed to via config. Do not commit them.

Run:  python scripts/make_fixtures.py
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "fixtures"
OUT.mkdir(parents=True, exist_ok=True)

# All strings below are invented. Any resemblance to a real entity is accidental.

COMPANY = [
    ("NORTHWIND TRADING LIMITED", "GB"),
    ("BLUE HARBOUR HOLDINGS LTD", "GB"),
    ("STELLARIS TECHNOLOGIES INC", "US"),
    ("CEDAR POINT LLC", "US"),
    ("RHEINTAL MASCHINENBAU GMBH", "DE"),
    ("ALPENGLOW LOGISTIK AG", "DE"),
    ("MERIDIAN CONSULTING SARL", "FR"),
    ("SOLEIL DISTRIBUTION SAS", "FR"),
    ("VERDE AGRICOLA SRL", "IT"),
    ("MONTE ROSA SPA", "IT"),
    ("DELTA PRIVATE LIMITED", "IN"),
    ("SUNRISE INFOTECH PVT LTD", "IN"),
    ("KANGAROO EXPORTS PTY LTD", "AU"),
    ("SILVERLEAF RESOURCES LIMITED", "CA"),
    ("OOO SEVERNY VETER", "RU"),
    ("PAO VOLGA RESURS", "RU"),
    ("PT NUSANTARA JAYA", "ID"),
    ("CV MITRA SEJAHTERA", "ID"),
    ("UAB VILNIUS LOGISTIKA", "LT"),
    ("SIA RIGA TRADE", "LV"),
    ("TOV DNIPRO AGRO", "UA"),
    ("EMERALD BAY VENTURES LTD", "IE"),
    ("PACIFICO COMERCIO LTDA", "BR"),
    ("ANDES MINERALES SA", "CL"),
    ("SAKURA DENKI KK", "JP"),
    ("HANGANG SHIPPING CO LTD", "KR"),
    ("ZHONGGUO HAIYANG GROUP", "CN"),
    ("DESERT ROSE GENERAL TRADING LLC", "AE"),
    ("ATLAS PROPERTIES PLC", "NG"),
    ("SAVANNA FOODS COMPANY LIMITED", "KE"),
]

INDIVIDUAL = [
    ("MR JONAS ELDERWOOD", "GB"),
    ("DR PRIYA NANDAKUMAR", "IN"),
    ("MS ELENA VASQUEZ", "ES"),
    ("PROF HENRIK LOFGREN", "SE"),
    ("SHEIKH RASHID AL FALASI", "AE"),
    ("MRS CAROLINE BEAUMONT", "FR"),
    ("HANNAH OKONKWO", "NG"),
    ("TOMAS KOWALCZYK", "PL"),
    ("MARIA DA SILVA SANTOS", "BR"),
    ("KENJI YAMAMOTO", "JP"),
    ("ABDUL RAHMAN BIN OMAR", "MY"),
    ("SVEN JOHANSSON", "SE"),
    ("DR AHMED EL SAYED", "EG"),
    ("LUCIA FERRARI", "IT"),
    ("DMITRI SOKOLOV", "RU"),
    ("RAVI S/O KRISHNAN", "SG"),
    ("VON HARTMANN FRIEDRICH", "DE"),
    ("MISS AISHA BALOGUN", "NG"),
    ("CARLOS DEL VALLE", "MX"),
    ("WEI CHEN", "CN"),
]

FAMILY_FIRM = [
    ("HARGREAVES & SONS LTD", "GB"),
    ("MULLER GEBRUEDER GMBH", "DE"),
    ("HERMANOS CASTILLO SA", "MX"),
    ("FRATELLI ROSSI E FIGLI", "IT"),
    ("DUPONT ET FILS SARL", "FR"),
    ("NAKAMURA FAMILY HOLDINGS", "JP"),
    ("O'BRIEN AND BROTHERS", "IE"),
    ("KOWALSKI I SYNOWIE", "PL"),
    ("AL IKHWAN TRADING", "AE"),
    ("SILVA E IRMAOS LTDA", "BR"),
    ("YILMAZ VE OGULLARI", "TR"),
    ("THE ABERNATHY FAMILY TRUST", "US"),
    ("VAN DER BERG EN ZONEN", "NL"),
    ("GEBROEDERS JANSEN", "NL"),
]

GOVERNMENT = [
    ("MINISTRY OF FINANCE", "GB"),
    ("DEPARTMENT OF TRANSPORT", "US"),
    ("MUNICIPALITY OF ROTTERDAM", "NL"),
    ("BUNDESMINISTERIUM FUER GESUNDHEIT", "DE"),
    ("MINISTERIO DE EDUCACION", "ES"),
    ("CENTRAL BANK OF NIGERIA", "NG"),
    ("NATIONAL WATER AUTHORITY", "KE"),
    ("PREFEITURA DE SAO PAULO", "BR"),
    ("MINISTERE DE LA JUSTICE", "FR"),
    ("FGUP KOSMOS", "RU"),
    ("COMUNE DI MILANO", "IT"),
    ("STATE OF QATAR TREASURY", "QA"),
    ("AGENCJA NARODOWA ROZWOJU", "PL"),
    ("RESERVE BANK COMMISSION", "IN"),
]


def rows_for(label, items):
    out = []
    for i, (name, cty) in enumerate(items):
        out.append({
            "parent_name": name,
            "parent_id": f"SYN-{label[:3].upper()}-{i:03d}",
            "parent_cty": cty,
            "entity_type": label,
        })
    return out


def main():
    all_rows = (
        rows_for("company", COMPANY)
        + rows_for("individual", INDIVIDUAL)
        + rows_for("family_firm", FAMILY_FIRM)
        + rows_for("government", GOVERNMENT)
    )
    # deterministic stratified split 60/20/20
    rng = random.Random(7)
    by_class = {}
    for r in all_rows:
        by_class.setdefault(r["entity_type"], []).append(r)

    train, val, test = [], [], []
    for label, items in by_class.items():
        rng.shuffle(items)
        n = len(items)
        n_tr = max(1, int(n * 0.6))
        n_va = max(1, int(n * 0.2))
        train += items[:n_tr]
        val += items[n_tr:n_tr + n_va]
        test += items[n_tr + n_va:]

    for name, rows in [("train", train), ("val", val), ("test", test)]:
        path = OUT / f"{name}_fixture.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(
                f, fieldnames=["parent_name", "parent_id", "parent_cty", "entity_type"])
            w.writeheader()
            w.writerows(rows)
        print(f"wrote {len(rows):3d} rows -> {path}")


if __name__ == "__main__":
    main()
