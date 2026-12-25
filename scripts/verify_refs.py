"""Look up each DOI in Crossref and save the raw record summary to docs/crossref_lookup.json."""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DOIS = {
    "mao2011": "10.1145/2063384.2063449",
    "ghodsi2011": None,
    "zaharia2010": "10.1145/1755913.1755940",
    "isard2009": "10.1145/1629575.1629601",
    "schroeder2006": "10.1145/1125274.1125276",
    "feitelson2004": "10.1007/11407522_1",
    "efron1979": "10.1214/aos/1176344552",
    "verma2015": "10.1145/2741948.2741964",
    "schroeder2010": "10.1109/TDSC.2009.4",
    "mualem2001": "10.1109/71.932708",
    "tsafrir2007": "10.1109/TPDS.2007.70606",
    "feitelson1997": "10.1007/3-540-63574-2_14",
    "reiss2012": "10.1145/2391229.2391236",
    "jain1984": None,
    "stuvel2023": "10.1145/3588029.3599738",
    "cho2014": "10.1109/ca.2014.9",
    "cai2023": "10.1109/fcce58525.2023.00010",
    "woodgaines2015": "10.1145/2775280.2792538",
    "kay1988": "10.1145/35043.35047",
    "jackson2001": "10.1007/3-540-45540-X_6",
    "yoo2003": "10.1007/10968987_3",
    "wierman2011": "10.1016/j.sorms.2010.07.002",
    "bansal2001": "10.1145/384268.378792",
    "malawski2015": "10.1016/j.future.2015.01.004",
    "rodriguez2014": "10.1109/tcc.2014.2314655",
    "cobham1954": "10.1287/opre.2.1.70",
    "whitt1993": "10.1111/j.1937-5956.1993.tb00094.x",
    "tirmazi2020": "10.1145/3342195.3387517",
    "harchol2013": "10.1017/cbo9781139226424",
}


def main():
    out = {}
    for key, doi in DOIS.items():
        if not doi:
            continue
        url = "https://api.crossref.org/works/" + urllib.parse.quote(doi)
        req = urllib.request.Request(url, headers={"User-Agent": "research-artifacts-verify/1.0 (mailto:rahul.kurpad@gmail.com)"})
        try:
            for attempt in range(5):
                try:
                    with urllib.request.urlopen(req, timeout=30) as r:
                        m = json.load(r)["message"]
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 429 or attempt == 4:
                        raise
                    time.sleep(5 * (attempt + 1))
            out[key] = dict(doi=doi, title=(m.get("title") or [""])[0], subtitle=(m.get("subtitle") or [""])[0],
                            authors=[f"{a.get('given', '')} {a.get('family', '')}".strip() for a in m.get("author", [])],
                            container=(m.get("container-title") or [""])[0], volume=m.get("volume"),
                            issue=m.get("issue"), page=m.get("page"),
                            year=(m.get("issued", {}).get("date-parts") or [[None]])[0][0])
        except Exception as e:
            out[key] = dict(doi=doi, error=str(e))
        time.sleep(2)
    p = Path(__file__).resolve().parents[1] / "docs" / "crossref_lookup.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(out, indent=1, sort_keys=True))
    for k, v in out.items():
        print(k, v.get("year"), v.get("title", v.get("error"))[:80], "|", v.get("container", ""), v.get("volume"), v.get("page"), "|", len(v.get("authors", [])))


if __name__ == "__main__":
    sys.exit(main())
