"""Contract jurisdictions and policy coverage (FR-COMP-09).

Countries are ISO 3166-1 alpha-2 codes, plus `EU`. Policies store a country
*name* (the catalog's dropdown, services/policy_catalog.py), so names are
mapped to codes here. A policy for the EU covers every member state; a
"Global" or unknown country covers no particular jurisdiction (it is the
company's own rule, not a country's law)."""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set

EU_MEMBERS = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV",
    "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}

COUNTRY_CODES: Dict[str, str] = {
    "Afghanistan": "AF", "Albania": "AL", "Algeria": "DZ", "Andorra": "AD", "Angola": "AO",
    "Antigua and Barbuda": "AG", "Argentina": "AR", "Armenia": "AM", "Australia": "AU", "Austria": "AT",
    "Azerbaijan": "AZ", "Bahamas": "BS", "Bahrain": "BH", "Bangladesh": "BD", "Barbados": "BB",
    "Belarus": "BY", "Belgium": "BE", "Belize": "BZ", "Benin": "BJ", "Bhutan": "BT", "Bolivia": "BO",
    "Bosnia and Herzegovina": "BA", "Botswana": "BW", "Brazil": "BR", "Brunei": "BN", "Bulgaria": "BG",
    "Burkina Faso": "BF", "Burundi": "BI", "Cabo Verde": "CV", "Cambodia": "KH", "Cameroon": "CM",
    "Canada": "CA", "Central African Republic": "CF", "Chad": "TD", "Chile": "CL", "China": "CN",
    "Colombia": "CO", "Comoros": "KM", "Congo": "CG", "Costa Rica": "CR", "Côte d'Ivoire": "CI",
    "Croatia": "HR", "Cuba": "CU", "Cyprus": "CY", "Czechia": "CZ", "Democratic Republic of the Congo": "CD",
    "Denmark": "DK", "Djibouti": "DJ", "Dominica": "DM", "Dominican Republic": "DO", "Ecuador": "EC",
    "Egypt": "EG", "El Salvador": "SV", "Equatorial Guinea": "GQ", "Eritrea": "ER", "Estonia": "EE",
    "Eswatini": "SZ", "Ethiopia": "ET", "Fiji": "FJ", "Finland": "FI", "France": "FR", "Gabon": "GA",
    "Gambia": "GM", "Georgia": "GE", "Germany": "DE", "Ghana": "GH", "Greece": "GR", "Grenada": "GD",
    "Guatemala": "GT", "Guinea": "GN", "Guinea-Bissau": "GW", "Guyana": "GY", "Haiti": "HT",
    "Honduras": "HN", "Hungary": "HU", "Iceland": "IS", "India": "IN", "Indonesia": "ID", "Iran": "IR",
    "Iraq": "IQ", "Ireland": "IE", "Italy": "IT", "Jamaica": "JM", "Japan": "JP", "Jordan": "JO",
    "Kazakhstan": "KZ", "Kenya": "KE", "Kiribati": "KI", "Kuwait": "KW", "Kyrgyzstan": "KG", "Laos": "LA",
    "Latvia": "LV", "Lebanon": "LB", "Lesotho": "LS", "Liberia": "LR", "Libya": "LY",
    "Liechtenstein": "LI", "Lithuania": "LT", "Luxembourg": "LU", "Madagascar": "MG", "Malawi": "MW",
    "Malaysia": "MY", "Maldives": "MV", "Mali": "ML", "Malta": "MT", "Marshall Islands": "MH",
    "Mauritania": "MR", "Mauritius": "MU", "Mexico": "MX", "Micronesia": "FM", "Moldova": "MD",
    "Monaco": "MC", "Mongolia": "MN", "Montenegro": "ME", "Morocco": "MA", "Mozambique": "MZ",
    "Myanmar": "MM", "Namibia": "NA", "Nauru": "NR", "Nepal": "NP", "Netherlands": "NL",
    "New Zealand": "NZ", "Nicaragua": "NI", "Niger": "NE", "Nigeria": "NG", "North Korea": "KP",
    "North Macedonia": "MK", "Norway": "NO", "Oman": "OM", "Pakistan": "PK", "Palau": "PW",
    "Palestine": "PS", "Panama": "PA", "Papua New Guinea": "PG", "Paraguay": "PY", "Peru": "PE",
    "Philippines": "PH", "Poland": "PL", "Portugal": "PT", "Qatar": "QA", "Romania": "RO", "Russia": "RU",
    "Rwanda": "RW", "Saint Kitts and Nevis": "KN", "Saint Lucia": "LC",
    "Saint Vincent and the Grenadines": "VC", "Samoa": "WS", "San Marino": "SM",
    "Sao Tome and Principe": "ST", "Saudi Arabia": "SA", "Senegal": "SN", "Serbia": "RS",
    "Seychelles": "SC", "Sierra Leone": "SL", "Singapore": "SG", "Slovakia": "SK", "Slovenia": "SI",
    "Solomon Islands": "SB", "Somalia": "SO", "South Africa": "ZA", "South Korea": "KR",
    "South Sudan": "SS", "Spain": "ES", "Sri Lanka": "LK", "Sudan": "SD", "Suriname": "SR",
    "Sweden": "SE", "Switzerland": "CH", "Syria": "SY", "Taiwan": "TW", "Tajikistan": "TJ",
    "Tanzania": "TZ", "Thailand": "TH", "Timor-Leste": "TL", "Togo": "TG", "Tonga": "TO",
    "Trinidad and Tobago": "TT", "Tunisia": "TN", "Turkey": "TR", "Turkmenistan": "TM", "Tuvalu": "TV",
    "Uganda": "UG", "Ukraine": "UA", "United Arab Emirates": "AE", "United Kingdom": "GB",
    "United States": "US", "Uruguay": "UY", "Uzbekistan": "UZ", "Vanuatu": "VU", "Vatican City": "VA",
    "Venezuela": "VE", "Vietnam": "VN", "Yemen": "YE", "Zambia": "ZM", "Zimbabwe": "ZW",
    "European Union": "EU",
}
VALID_CODES: Set[str] = set(COUNTRY_CODES.values())
_BY_LOWER = {k.casefold(): v for k, v in COUNTRY_CODES.items()}
NAME_BY_CODE = {v: k for k, v in COUNTRY_CODES.items()}

FIELDS = ("governing_law", "parties", "place_of_performance", "forum")


def to_code(value: Optional[str]) -> Optional[str]:
    """An ISO code from a code or a catalog country name; None if unknown."""
    if not value:
        return None
    raw = str(value).strip()
    if raw.upper() in VALID_CODES:
        return raw.upper()
    return _BY_LOWER.get(raw.casefold())


def covered_codes(policy_countries: Iterable[Optional[str]]) -> Set[str]:
    codes: Set[str] = set()
    for c in policy_countries:
        code = to_code(c)
        if code == "EU":
            codes |= EU_MEMBERS | {"EU"}
        elif code:
            codes.add(code)
    return codes


def contract_codes(values: Optional[Dict[str, Any]]) -> List[str]:
    """Governing law + parties' countries + place of performance, found
    entries only, in that order, without repeats. The forum is where a
    dispute is heard, not a law the contract must meet, so it is not counted."""
    out: List[str] = []

    def add(code: Optional[str]) -> None:
        if code and code not in out:
            out.append(code)

    values = values or {}

    def found(key: str) -> dict:
        entry = values.get(key) or {}
        return entry if entry.get("status") == "found" else {}

    add(to_code(found("governing_law").get("value")))
    for p in found("parties").get("value") or []:
        add(to_code((p or {}).get("country")))
    add(to_code(found("place_of_performance").get("value")))
    return out


def coverage_gaps(values: Optional[Dict[str, Any]], policy_countries: Iterable[Optional[str]]) -> List[str]:
    covered = covered_codes(policy_countries)
    return [c for c in contract_codes(values) if c not in covered]


def verify_codes(values: Dict[str, Any]) -> Dict[str, Any]:
    """Codes the model returned that are not ISO codes make the entry
    `unclear` with a note: an unknown code must never count as covered or
    as a gap."""
    for key in ("governing_law", "place_of_performance"):
        entry = values.get(key)
        if entry and entry.get("status") == "found" and to_code(entry.get("value")) is None:
            entry.update(status="unclear", value=None, note=f"Not verified: {entry.get('value')!r} is not a country code")
        elif entry and entry.get("status") == "found":
            entry["value"] = to_code(entry["value"])
    parties = values.get("parties")
    if parties and parties.get("status") == "found":
        for p in parties.get("value") or []:
            if p is not None:
                p["country"] = to_code(p.get("country"))
    forum = values.get("forum")
    if forum and forum.get("status") == "found" and isinstance(forum.get("value"), dict):
        forum["value"]["country"] = to_code(forum["value"].get("country"))
    return values


def merge_extracted(existing: Optional[Dict[str, Any]], extracted: Dict[str, Any]) -> Dict[str, Any]:
    """New extraction over the stored record: values a user set are kept
    (FR-EXT-04, as for `category`), every other field takes the new value."""
    existing = existing or {}
    user_set = set(existing.get("user_set") or [])
    values = dict(extracted)
    for key in user_set:
        if key in (existing.get("values") or {}):
            values[key] = existing["values"][key]
    return {"status": "done", "values": values, "user_set": sorted(user_set), "stale": False}
