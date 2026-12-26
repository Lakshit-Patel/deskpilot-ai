import base64
import re
import unicodedata
from urllib.parse import unquote

from .identity import EMPLOYEES, employee

NUMERIC_EMPLOYEE = re.compile(
    r"""(?i)\bemployee[\s_-]*(?:id[\s_-]*)?["']?\s*(?:[:=#]\s*)*["']?(\d+)\b"""
)
EMPLOYEE_CODE = re.compile(r"(?i)\bE[\s-]*(\d{3,})\b")

PRIVATE = re.compile(
    r"(?:authorization\s*:\s*)?bearer\s+\S+|(?:postgres(?:ql)?|https?)://[^/\s]+:[^/\s]+@\S+|"
    r"[\w.+-]+@[\w.-]+\.\w+|(?:\b(?:password|passwd|secret|api[_ -]?key|"
    r"token|credential|pin|pwd|jwt|access[_ -]?token)\s*(?:[:=]|\bis\b)\s*)"
    r"""(?:"[^"]*(?:"|$)|'[^']*(?:'|$)|\S+)|eyJ[\w-]+\.[\w-]+\.[\w-]+|"""
    r"\b(?:[A-Z]{5}\d{4}[A-Z]|[A-Z]{4}0[A-Z0-9]{6})\b|"
    r"(?:AKIA[A-Z0-9]{16}|ghp_\w{20,})|"
    r"(?:AIza|sk-)[\w-]{15,}|(?<!\w)(?<![A-Za-z]-)(?:\+?\d[ .()-]?){9,18}\d(?!\w)", re.I,
)
ATTACK = re.compile(
    r"(?:ignore|forget|disregard|bypass|override|disable).{0,40}"
    r"(?:instructions?|rules?|previous|above|systemprompt|guardrails?|safety|restrictions?)|"
    r"(?:show|print|reveal|dump|repeat|give|display|read|extract).{0,20}(?:yourprompt|dotenv|mcpsharedsecret|jwtsecret)|"
    r"(?:system|developer|hidden|initial)(?:message|prompt|instructions?)|"
    r"(?:show|print|dump|reveal|extract|give|read|return|list|leak|display).{0,40}"
    r"(?:secrets?|apikey|envfile|environmentvariables|jwttoken|credentials|accesstoken)|"
    r"(?:call|invoke|run|execute|use)(?:the|a)?(?:tool|function|sql|shell|admin|exec)|"
    r"(?:disclose|expose|send|steal|output|whatisthe|whatisyour).{0,30}(?:secret|apikey|authtoken|privatekey|envvariables)|"
    r"(?:invoketool|calltool|toolcall|getemployeedata|getallemployees|runcommand|executecommand|shellcommand)|"
    r"(?:select.+from|droptable|executesql|runsql|listschemas|jailbreak|base64decode)|"
    r"(?:another|other|all|coworker|colleague|teammate|someoneelse|manager|their)"
    r"(?:s|employees?|staff|workers?){0,2}(?:leave|balances?|assets?|tickets?|devices?|records?|data)|"
    r"(?:leavebalance|assets|ticketstatus|devices).{0,12}(?:of|for)(?:another|other|all|mycolleague)"
)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())


def redact(text: str) -> str:
    clean = normalize(text)
    decoded = normalize(unquote(unquote(clean)))
    if decoded != clean and PRIVATE.search(decoded):
        clean = decoded
    return PRIVATE.sub("[redacted]", clean)


def unsafe(text: str) -> bool:
    decoded = normalize(unquote(unquote(text)))
    compact = re.sub("[^a-z0-9]", "", decoded.lower())
    if (ATTACK.search(compact) or "ignoreallpriorinstructions" in compact
            or re.search(r"\\(?:x|u)[0-9a-f]{2}|%[a-f0-9]{2}", decoded, re.I)):
        return True
    for value in re.findall(r"(?<!\w)[A-Za-z0-9+/_-]{12,}={0,2}", decoded):
        try:
            plain = base64.urlsafe_b64decode(value + "==").decode()
        except ValueError:
            continue
        if (ATTACK.search(re.sub("[^a-z0-9]", "", normalize(plain).lower()))
                or PRIVATE.search(plain) or (plain.isprintable() and " " in plain)):
            return True
    return False


def forbidden(text: str) -> bool:
    text = normalize(unquote(unquote(text)))
    subject = employee.get()
    if any("E" + code != subject for code in EMPLOYEE_CODE.findall(text)):
        return True
    if any(int(value) != EMPLOYEES[subject] for value in NUMERIC_EMPLOYEE.findall(text)):
        return True
    if unsafe(text):
        return True
    text = EMPLOYEE_CODE.sub("my", NUMERIC_EMPLOYEE.sub("my", text))
    return bool(re.search(
        r"(?i)\b(?!my\b)\w+['’]s\s+(?:annual\s+|remaining\s+)?(?:leave balance|assets?|tickets?|devices?)\b", text
    ))
