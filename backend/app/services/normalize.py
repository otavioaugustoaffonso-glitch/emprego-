"""Normalização de dados de vagas: texto, URL, salário, modalidade, senioridade, local.

Regra de ouro: quando a informação não existe na fonte, devolver None. Nada é inventado.
"""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup

BR_STATES = {
    "AC": "acre", "AL": "alagoas", "AP": "amapa", "AM": "amazonas", "BA": "bahia", "CE": "ceara",
    "DF": "distrito federal", "ES": "espirito santo", "GO": "goias", "MA": "maranhao",
    "MT": "mato grosso", "MS": "mato grosso do sul", "MG": "minas gerais", "PA": "para",
    "PB": "paraiba", "PR": "parana", "PE": "pernambuco", "PI": "piaui", "RJ": "rio de janeiro",
    "RN": "rio grande do norte", "RS": "rio grande do sul", "RO": "rondonia", "RR": "roraima",
    "SC": "santa catarina", "SP": "sao paulo", "SE": "sergipe", "TO": "tocantins",
}
STATE_NAME_TO_UF = {v: k for k, v in BR_STATES.items()}


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def norm(text: str | None) -> str:
    """minúsculas, sem acento, só alfanuméricos e espaços."""
    if not text:
        return ""
    t = strip_accents(text.lower())
    t = re.sub(r"[^a-z0-9+#./ ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def html_to_text(value: str | None) -> str | None:
    if not value:
        return None
    raw = html.unescape(value) if "&lt;" in value else value
    soup = BeautifulSoup(raw, "html.parser")
    for br in soup.find_all(["br"]):
        br.replace_with("\n")
    for tag in soup.find_all(["p", "li", "h1", "h2", "h3", "h4", "h5", "div", "ul", "ol", "tr"]):
        if tag.name == "li":
            tag.insert(0, "\n• ")
        else:
            tag.insert(0, "\n")
        tag.append("\n")
    text = soup.get_text()
    text = html.unescape(text).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip() or None


TRACKING_PARAMS = re.compile(r"^(utm_|ref|refid|trk|trackingid|src|source|fbclid|gclid|mc_|_hs|lipi|from|position|pagenum)", re.I)


def canonical_url(url: str) -> str:
    """Remove parâmetros de rastreamento e normaliza host/caminho para deduplicação."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    # subdomínios regionais do LinkedIn (br.linkedin.com) -> linkedin.com
    host = re.sub(r"^[a-z]{2}\.linkedin\.com$", "linkedin.com", host)
    path = re.sub(r"/+$", "", parts.path) or "/"
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False) if not TRACKING_PARAMS.match(k)]
    # LinkedIn: o id fica no caminho /jobs/view/<slug>-<id>
    m = re.search(r"linkedin\.com$", host) and re.search(r"/jobs/view/(?:[^/]*?-)?(\d{6,})", path)
    if m:
        return f"https://linkedin.com/jobs/view/{m.group(1)}"
    if "indeed." in host:
        jk = dict(query).get("jk") or dict(query).get("vjk")
        if jk:
            return f"https://{host}/viewjob?jk={jk}"
    return urlunsplit(("https", host, path, urlencode(sorted(query)), ""))


COMPANY_SUFFIXES = re.compile(
    r"\b(ltda|s\.?a\.?|sa|inc|llc|ltd|gmbh|corp|corporation|co|company|eireli|me|epp|group|grupo|brasil|brazil)\b\.?",
    re.I,
)


def normalize_company(name: str | None) -> str:
    if not name:
        return ""
    n = norm(name)
    n = COMPANY_SUFFIXES.sub(" ", n)
    return re.sub(r"\s+", " ", n).strip()


SENIORITY_WORDS = r"\b(jr|junior|pleno|pl|sr|senior|i{1,3}|iv|lead|staff|principal|especialista|estagiario|estagio|trainee|intern)\b"


def normalize_title(title: str | None) -> str:
    t = norm(title)
    t = re.sub(r"\((m|f|d|w)[/|](m|f|d|w)([/|](m|f|d|w|x|div))?\)", " ", t)
    t = re.sub(r"\b(vaga|vagas|oportunidade|remoto|remote|hibrido|hybrid|presencial|home office)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def job_fingerprint(title: str | None, company: str | None, city: str | None) -> str:
    """Chave de deduplicação entre fontes: título + empresa + cidade normalizados."""
    base = "|".join([normalize_title(title), normalize_company(company), norm(city)])
    return hashlib.sha256(base.encode()).hexdigest()[:40]


# --------------------------------------------------------------------- modalidade
REMOTE_RE = re.compile(r"\b(100% remot[oa]|remot[oa]|home office|home-office|trabalho remoto|remote|anywhere|work from home|wfh|teletrabalho)\b", re.I)
HYBRID_RE = re.compile(r"\b(h[ií]brid[oa]|hybrid)\b", re.I)
ONSITE_RE = re.compile(r"\b(presencial|on-site|onsite|in office|in-office)\b", re.I)


def detect_work_mode(*texts: str | None) -> str | None:
    """Detecta modalidade. Títulos/local têm prioridade sobre a descrição (passe nessa ordem)."""
    for text in texts:
        if not text:
            continue
        if HYBRID_RE.search(text):
            return "hybrid"
        if REMOTE_RE.search(text):
            return "remote"
        if ONSITE_RE.search(text):
            return "onsite"
    return None


# --------------------------------------------------------------------- senioridade
SENIORITY_ORDER = ["estagio", "trainee", "junior", "pleno", "senior", "especialista", "lideranca", "gestao"]


def detect_seniority(title: str | None, text: str | None = None) -> str | None:
    t = norm(title)
    rules = [
        (r"\b(estagio|estagiario|intern|internship)\b", "estagio"),
        (r"\b(trainee|aprendiz|apprentice)\b", "trainee"),
        (r"\b(jr|junior|entry level)\b", "junior"),
        (r"\b(pleno|pl|mid|mid level|ii)\b", "pleno"),
        (r"\b(sr|senior|iii)\b", "senior"),
        (r"\b(especialista|specialist|staff|principal|expert)\b", "especialista"),
        (r"\b(lead|lider|tech lead|coordenador|coordinator|supervisor)\b", "lideranca"),
        (r"\b(gerente|manager|head|diretor|director|vp|chief)\b", "gestao"),
    ]
    for pattern, level in rules:
        if re.search(pattern, t):
            return level
    if text:
        tx = norm(text)
        for pattern, level in rules[:5]:
            if re.search(r"(nivel|level|senioridade)\s*:?\s*" + pattern.strip(r"\b"), tx):
                return level
    return None


def seniority_from_years(years: float | None) -> str | None:
    if years is None:
        return None
    if years < 1:
        return "junior"
    if years < 3:
        return "junior"
    if years < 6:
        return "pleno"
    return "senior"


# --------------------------------------------------------------------- contrato
def detect_contract(text: str | None) -> str | None:
    if not text:
        return None
    t = norm(text)
    if re.search(r"\b(clt|efetivo|permanent|full time|full-time|tempo integral)\b", t):
        return "clt" if "clt" in t or "efetivo" in t else "full_time"
    if re.search(r"\b(pj|pessoa juridica|contractor|contract)\b", t):
        return "pj"
    if re.search(r"\b(estagio|internship|intern)\b", t):
        return "estagio"
    if re.search(r"\b(temporario|temporary)\b", t):
        return "temporario"
    if re.search(r"\b(freelance|freelancer|freela)\b", t):
        return "freelancer"
    return None


# --------------------------------------------------------------------- salário
@dataclass
class Salary:
    min: float | None
    max: float | None
    currency: str | None
    period: str | None
    text: str


_NUM = r"(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?)\s*(k|mil)?"


def _to_number(num: str, suffix: str | None) -> float:
    n = num.strip()
    if re.match(r"^\d{1,3}([.,]\d{3})+([.,]\d{1,2})?$", n):
        # separador de milhar . ou , ; decimais opcionais
        if re.search(r"[.,]\d{1,2}$", n) and not re.search(r"[.,]\d{3}$", n):
            n = re.sub(r"[.,](\d{1,2})$", r"#\1", n)
        n = n.replace(".", "").replace(",", "").replace("#", ".")
    else:
        n = n.replace(",", ".")
    value = float(n)
    if suffix and suffix.lower() in ("k", "mil"):
        value *= 1000
    return value


def parse_salary(text: str | None) -> Salary | None:
    """Extrai salário de um texto livre. Retorna None se não houver valor explícito."""
    if not text:
        return None
    t = text.replace("\xa0", " ")
    currency_re = r"(R\$|US\$|USD|\$|€|EUR|£|GBP|BRL)"
    m = re.search(currency_re + r"\s*" + _NUM + r"(?:\s*(?:-|–|a|até|to)\s*" + currency_re + r"?\s*" + _NUM + r")?", t, re.I)
    if not m:
        return None
    cur_raw = m.group(1).upper()
    currency = {"R$": "BRL", "BRL": "BRL", "US$": "USD", "USD": "USD", "$": "USD", "€": "EUR", "EUR": "EUR", "£": "GBP", "GBP": "GBP"}[cur_raw]
    try:
        lo = _to_number(m.group(2), m.group(3))
        hi = _to_number(m.group(5), m.group(6)) if m.group(5) else None
    except ValueError:
        return None
    if hi is not None and m.group(3) and not m.group(6):
        hi = hi * 1000 if hi < 1000 else hi
    if hi is not None and hi < lo:
        lo, hi = hi, lo
    tail = t[m.end(): m.end() + 30].lower()
    head = t[max(0, m.start() - 20): m.start()].lower()
    period = None
    if re.search(r"(/|por |per |a )\s*(h|hora|hour)", tail):
        period = "hour"
    elif re.search(r"(/|por |per |ao |a )\s*(ano|year|yr|annum)|anual|annual|yearly", tail + head):
        period = "year"
    elif re.search(r"(/|por |per |ao |a )\s*(m[eê]s|month)|mensal|monthly", tail + head):
        period = "month"
    elif currency == "BRL":
        period = "month" if lo < 100000 else "year"
    elif lo >= 20000:
        period = "year"
    if lo <= 0:
        return None
    return Salary(min=lo, max=hi, currency=currency, period=period, text=t[m.start(): m.end()].strip())


def monthly_value(amount: float | None, period: str | None) -> float | None:
    if amount is None:
        return None
    if period == "year":
        return amount / 12
    if period == "hour":
        return amount * 168
    return amount


# --------------------------------------------------------------------- local
@dataclass
class Location:
    city: str | None
    state: str | None
    country: str | None


def parse_location(text: str | None) -> Location:
    if not text:
        return Location(None, None, None)
    t = text.strip()
    parts = [p.strip() for p in re.split(r"[,\-–|/]", t) if p.strip()]
    city = state = country = None
    for p in parts:
        up = p.upper()
        n = norm(p)
        if up in BR_STATES:
            state = up
            country = country or "Brasil"
        elif n in STATE_NAME_TO_UF and city is None and any(q.strip().upper() in BR_STATES for q in parts):
            city = p  # "São Paulo, SP": nome do estado usado como cidade
        elif n in STATE_NAME_TO_UF:
            state = STATE_NAME_TO_UF[n]
            country = country or "Brasil"
        elif n in ("brasil", "brazil", "br"):
            country = "Brasil"
        elif n in ("remote", "remoto", "anywhere", "worldwide", "home office", "hibrido", "hybrid", "presencial"):
            continue
        elif n in ("usa", "us", "united states", "estados unidos", "united states of america"):
            country = "Estados Unidos"
        elif city is None and len(n) > 1:
            city = p
        elif country is None and len(n) > 2:
            country = p
    return Location(city, state, country)


# --------------------------------------------------------------------- datas
def parse_date(value) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            ts = float(value)
            if ts > 1e12:
                ts /= 1000
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        s = str(value).strip()
        if s.isdigit():
            return parse_date(int(s))
        if re.match(r"^[A-Z][a-z]{2}, \d", s):
            return parsedate_to_datetime(s).astimezone(timezone.utc)
        s = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


_SALARY_LINE = re.compile(
    r"\b(sal[aá]rio|remunera[cç][aã]o|faixa salarial|bolsa[- ]aux[ií]lio|salary|compensation|pay range|base pay|wage)\b", re.I)


def salary_from_description(description: str | None) -> Salary | None:
    """Procura salário explícito na descrição, apenas em linhas que falam de remuneração.

    Nunca estima: se nenhuma linha com palavra de remuneração trouxer um valor com moeda, retorna None.
    """
    if not description:
        return None
    for line in re.split(r"[\n|]+|(?<=[.!?])\s+", description):
        if len(line) > 400 or not _SALARY_LINE.search(line):
            continue
        sal = parse_salary(line)
        if sal and (sal.min or sal.max) and (sal.min or sal.max) >= 100:
            return sal
    return None
