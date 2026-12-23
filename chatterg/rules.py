"""Checks that run before search: personal data, advice, scheme and topic."""
import re

_DIGITS = r"(?:\d[\s\-./]?)"
PERSONAL_DATA = [
    re.compile(r"\b[a-z]{5}[\s-]?\d{4}[\s-]?[a-z]\b", re.I),  # PAN
    re.compile(r"[^\s@]+\s*@\s*[^\s@]+"),  # email or UPI ID
    re.compile(rf"(?<!\d)(?:\+?{_DIGITS}{{8,20}}\d)(?!\d)"),  # phone, Aadhaar, account number
    re.compile(r"\b(?:otp|one[\s-]time (?:password|code)|pin|cvv)\b\D{0,20}\d{3,8}\b", re.I),
    re.compile(r"\b\d{3,8}\b\D{0,12}\b(?:otp|one[\s-]time (?:password|code))\b", re.I),
    re.compile(r"\b(?:account|a/c|acct|folio|aadhaar|aadhar|pan)\b\D{0,20}\d{4,}", re.I),
]


def has_personal_data(text: str) -> bool:
    return any(pattern.search(text) for pattern in PERSONAL_DATA)


ADVICE = re.compile(
    r"\b(should (?:i|we|my)|shall i|recommend\w*|suggest\w*|advi[cs]e|best|better|worst|safest|top \d*\s*(?:mutual )?funds?"
    r"|worth (?:it|investing|buying)|right (?:fund|scheme|one) for|good (?:fund|scheme|investment|idea|time|choice|option)"
    r"|which (?:\w+ ){0,2}(?:funds?|schemes?|one)"
    r"|is it (?:safe|wise|good|ok|okay)|safe to invest|(?:buy|sell|invest|redeem|switch|exit) now|buy or sell|(?:hold|sell|stay|keep) or (?:sell|exit|hold|redeem|switch)"
    r"|where (?:do|can|to|should) (?:i )?invest|how much (?:do i|to) invest|suitable for me|good for me"
    r"|will (?:it|this|the|my|parag)\b.*\b(?:grow|rise|fall|go up|go down|double|increase|crash)|predict\w*|make me rich)\b",
    re.I,
)


def is_advice(text: str) -> bool:
    return bool(ADVICE.search(text))


# Returns, prices and other live figures are out of scope, so they are never answered.
OUT_OF_SCOPE = re.compile(
    r"\b(returns?|cagr|xirr|performance|performed|perform|profits?|rating|ranked|rank|stars?|aum"
    r"|(?:today'?s?|current|latest|live|now) nav|nav (?:of|for|today|now|on)|calculate|calculator|how much will)\b",
    re.I,
)

OTHER_FUND_HOUSE = re.compile(
    r"\b(axis|sbi|hdfc|icici|nippon|kotak|mirae|quant|uti|tata|dsp|aditya birla|absl|franklin|motilal|edelweiss"
    r"|canara|invesco|bandhan|hsbc|sundaram|baroda|zerodha|navi|groww (?!app)|mahindra|lic|jm|whiteoak|bajaj|union|pgim|360 one)\b",
    re.I,
)
# PPFAS schemes that ChatterG has no sources for. The words are also general fund types.
OTHER_PPFAS_SCHEME = re.compile(r"\b(large cap|arbitrage|dynamic asset allocation) fund\b", re.I)
PPFAS = re.compile(r"\b(parag parikh|ppfas)\b", re.I)
UNNAMED_SCHEME = re.compile(r"\b(this|that|the|my) (?:scheme|fund|one)\b|\b(?:its|it's)\b", re.I)

# Order matters: the first match wins.
TOPICS = [
    ("cas", r"consolidated|\bcas\b"),
    ("statement", r"statement"),
    ("exit_load_why", r"^(?=.*exit (?:load|fee|charge))(?=.*\b(?:why|purpose|reason)\b)"),
    ("exit_load", r"exit[\s-]*(?:load|fee|charge)"),
    ("entry_load", r"entry[\s-]*load"),
    ("early_exit", r"^(?=.*(?:withdraw|redeem|exit|sell|take (?:out|my)))(?=.*\b(?:before|after|within|early|any ?time|\d+ (?:day|month|year)s?)\b)(?!.*\b(?:when|how long)\b)"),
    ("lock_in", r"lock(?:ed|ing)?\b|lock-?\s?in"),
    ("base_expense", r"base expense|\bber\b"),
    ("expense_ratio", r"expense|\bter\b|\bannual (?:fee|charge)|\bfund (?:fee|charge)"),
    ("min_redemption", r"^(?=.*\b(?:min|minimum|least|smallest|lowest)\b)(?=.*(?:redeem|redemption|withdraw))"),
    ("min_lumpsum", r"^(?=.*\b(?:min|minimum|least|smallest|lowest)\b)(?=.*(?:lump\s?sum|invest|purchase|amount|buy))(?!.*\bsips?\b)"),
    ("sip", r"\bsips?\b|systematic investment"),
    ("riskometer", r"risk[\s-]*o?[\s-]*meter|risk levels?"),
    ("scheme_risk", r"risk"),
    ("fund_manager", r"manage[sr]\b|managers|managed by|who runs"),
    ("benchmark", r"benchmark"),
    ("elss", r"\belss\b|80c|tax (?:benefit|saving|deduction)"),
    ("nav", r"\bnav\b|net asset value"),
    ("plans", r"direct (?:plans?|vs|and|or|mutual)|regular (?:plans?|vs|and|or)"),
    ("swp", r"\bswp\b|systematic withdrawal"),
    ("stp", r"\bstp\b|systematic transfer"),
    ("redemption", r"redeem|redemption|withdraw"),
    ("complaint", r"complain|grievance|scores"),
    ("invest_direct", r"invest directly|directly invest"),
    ("amc", r"\bamc\b|asset management compan"),
    ("diversification", r"diversif"),
    ("index_fund", r"index fund"),
    ("launch", r"launch|allotment|started|inception|how old"),
    ("scheme_type", r"what (?:type|kind)|invests? in|category"),
]
_TOPICS = [(name, re.compile(pattern, re.I)) for name, pattern in TOPICS]


def find_topic(text: str) -> str | None:
    return next((name for name, pattern in _TOPICS if pattern.search(text)), None)
