#!/usr/bin/env python3
"""
ET partitioning from SWAT2012 / SWAT-T daily output (Wang et al., 2022, STOTEN 809:151159, Eqs. 10-21)

Usage:   python et_split.py <TxtInOut dir> [--lulc FRSE,FRSD,FRST]
Reads:   file.cio, output.hru (daily, IPRINT=1), plant.dat (BLAI), *.hru (CANMX)
Writes:  et_daily.csv, et_annual.csv (in the current directory, units: mm)

Citation required (see LICENSE): https://doi.org/10.1016/j.scitotenv.2021.151159
"""
import argparse, csv, re, sys
from datetime import date, timedelta
from pathlib import Path

LAI_FULL = 3.0  # at LAI >= 3, all remaining ET is transpiration


def lines(path):
    with open(path, encoding="latin-1") as f:
        yield from f


def labelled(path, name):
    """Read a 'value | NAME : description' parameter from a SWAT input file"""
    for s in lines(path):
        m = re.match(rf"\s*(\S+)\s*\|\s*{name}\b", s)
        if m:
            return float(m.group(1))
    sys.exit(f"Parameter {name} not found in {path.name}")


def read_blai(path):
    """plant.dat: return {plant code: BLAI}"""
    rows = [s.split() for s in lines(path)]
    blai = {}
    for head, nxt in zip(rows, rows[1:]):
        if (len(head) == 3 and head[0].isdigit() and head[2].isdigit()
                and re.fullmatch(r"[A-Za-z]\w{0,3}", head[1])):
            blai[head[1].upper()] = float(nxt[2])
    return blai


def split_et(precip, et, lai, canmx, blai, can0):
    """Partition one day. Returns (Ecan, T, Es, canopy water carried to the next day)"""
    canday = canmx * lai / blai if blai > 0 else 0.0      # Eq. 3
    cant = min(canday, precip + can0)                     # Eqs. 10-11
    ecan = min(cant, et)                                  # Eqs. 12, 15
    rest = et - ecan                                      # Eqs. 14, 17
    t = rest * min(lai / LAI_FULL, 1.0)                   # Eqs. 18, 20
    return ecan, t, rest - t, cant - ecan                 # Eqs. 19, 21, 13, 16


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("txtinout", type=Path)
    ap.add_argument("--lulc", default="FRSE,FRSD,FRST", help="forest land-use codes, comma separated")
    a = ap.parse_args()
    d = a.txtinout
    forest = {c.strip().upper() for c in a.lulc.split(",")}

    cio = d / "file.cio"
    if labelled(cio, "IPRINT") != 1:
        sys.exit("Daily output required: set IPRINT=1 in file.cio and rerun SWAT")
    nbyr, iyr, idaf, idal, nyskip = (int(labelled(cio, k)) for k in
                                     ("NBYR", "IYR", "IDAF", "IDAL", "NYSKIP"))
    start = date(iyr + nyskip, 1, 1)
    if nyskip == 0 and idaf > 1:
        start += timedelta(idaf - 1)
    last = iyr + nbyr - 1
    end = date(last, 1, 1) + timedelta(idal - 1) if idal > 0 else date(last, 12, 31)

    blai = read_blai(d / "plant.dat")
    area_re = re.compile(r"\.\d{5}E[+-]\d\d")                     # AREAkm2 (e10.5)
    num_re = re.compile(r"-?\d*\.(?:\d+E[+-]\d\d|\d{3})|\*+|NaN")  # values may run together

    col = None
    state = {}   # GIS -> [next date, can0, CANMX]
    annual = {}  # (year, sub, hru, lulc, area) -> [days, P, ET, Ecan, T, Es]
    seen = set()

    with open("et_daily.csv", "w", newline="", encoding="utf-8") as fo:
        out = csv.writer(fo)
        out.writerow("date sub hru lulc area_km2 precip_mm lai et_mm ecan_mm t_mm es_mm".split())

        for s in lines(d / "output.hru"):
            if col is None:                       # find the header; columns are 10 characters wide
                if s.startswith("LULC") and "AREAkm2" in s:
                    tail = s.rstrip("\n").split("AREAkm2", 1)[1]
                    names = [tail[i:i + 10].strip() for i in range(0, len(tail), 10)]
                    try:
                        col = [names.index(n) for n in ("PRECIPmm", "ETmm", "LAI")]
                    except ValueError:
                        sys.exit("output.hru lacks PRECIPmm / ETmm / LAI: check the output variables set in file.cio")
                continue

            m = area_re.search(s)
            if not m:
                continue
            lulc = s[:4].strip().upper()
            seen.add(lulc)
            if lulc not in forest:
                continue
            key = s[4:m.start()].split()          # HRU GIS SUB MGT MON  (or ... MO DA YR)
            gis, sub = key[1], int(key[2])
            if gis not in state:
                state[gis] = [start, 0.0, labelled(d / f"{gis}.hru", "CANMX")]
            st = state[gis]
            day = st[0]
            # skip yearly and average-annual summary rows
            if day > end:
                continue
            if len(key) >= 7:                     # ICALEN=1: month day year
                if not all(x.isdigit() for x in key[-3:]) or \
                        [int(x) for x in key[-3:]] != [day.month, day.day, day.year]:
                    continue
            elif key[-1] != str(day.timetuple().tm_yday):
                continue
            if lulc not in blai:
                sys.exit(f"{lulc} not found in plant.dat")

            v = num_re.findall(s[m.end():])
            p, et, lai = (float(v[i]) for i in col)
            ecan, t, es, st[1] = split_et(p, et, lai, st[2], blai[lulc], st[1])
            st[0] = day + timedelta(1)

            hru, area = int(gis[-4:]), float(m.group())
            out.writerow([day, sub, hru, lulc, area, p, lai, et,
                          round(ecan, 3), round(t, 3), round(es, 3)])
            tot = annual.setdefault((day.year, sub, hru, lulc, area), [0] * 6)
            for i, x in enumerate((1, p, et, ecan, t, es)):
                tot[i] += x

    if col is None:
        sys.exit("Header not found in output.hru")
    if not annual:
        sys.exit(f"No daily data for forest HRUs. Land-use codes in the file: {sorted(seen)}; specify them with --lulc")

    with open("et_annual.csv", "w", newline="", encoding="utf-8") as fo:
        out = csv.writer(fo)
        out.writerow("year sub hru lulc area_km2 days precip_mm et_mm ecan_mm t_mm es_mm".split())
        for k, v in sorted(annual.items()):
            out.writerow([*k, v[0], *(round(x, 1) for x in v[1:])])
    print(f"Done: {len(state)} HRU(s), starting {start} -> et_daily.csv, et_annual.csv")


if __name__ == "__main__":
    main()
