"""Checks done by ordinary code, so no model gets to mark its own work.

1. sentences      split passages into numbered sentences; agents point at them, never retype them
2. compare_limits decide whether 11.5% is inside "12.0% or lower"
3. calculate      do the arithmetic, using only numbers that came from evidence
4. check_answer   does every figure and citation in the final answer trace back?
"""
import ast
import operator
import re

# 2,200 and 2,58,600 are one number each; 3500,32 is two.
NUMBER = re.compile(r"(?:(?<!\d)\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d)|\d+)(?:\.\d+)?")

def numbers(text: str) -> list[float]:
    return [float(n.replace(",", "")) for n in NUMBER.findall(text)]


def sentences(text: str) -> list[tuple[int, int]]:
    """The (start, end) of every sentence, so evidence is always the document's own words."""
    spans, start = [], 0
    for stop in [*re.finditer(r"(?<=[.!?])\s+|\n+", text), None]:
        end = stop.start() if stop else len(text)
        if re.search(r"\w", text[start:end]):
            spans.append((start, end))
        start = stop.end() if stop else end
    return spans


# Limits as documents write them. Each has a test for a value v against the limits a and b.
LIMITS = [
    (re.compile(r"above ([\d.]+)% and up to ([\d.]+)%"), lambda v, a, b: a < v <= b),
    (re.compile(r"between ([\d.]+)% and ([\d.]+)%"), lambda v, a, b: a <= v <= b),
    (re.compile(r"([\d.]+)%(?: \w+)? or (?:lower|less|below)()"), lambda v, a, b: v <= a),
    (re.compile(r"([\d.]+)%(?: \w+)? or (?:higher|more|above)()"), lambda v, a, b: v >= a),
    (re.compile(r"(?:above|over|more than) ([\d.]+)%(?! and up to)()"), lambda v, a, b: v > a),
    (re.compile(r"(?:below|under|less than) ([\d.]+)%()"), lambda v, a, b: v < a),
]


WEIGHTS = [
    (re.compile(r"up to ([\d.]+) tonnes"), lambda v, a: v <= a),
    (re.compile(r"([\d.]+) tonnes or more"), lambda v, a: v >= a),
    (re.compile(r"above ([\d.]+) tonnes"), lambda v, a: v > a),
]


def compare_limits(question: str, sentence: str) -> tuple[bool, str] | None:
    """Compare percentages and tonnes in the question with limits in a sentence, such as "11.5% moisture"
    with "moisture is 12.0% or lower". Small models get these comparisons wrong.

    Returns (fits, note), or None when there is nothing to compare.
    """
    found = []
    for value, thing in re.findall(r"([\d.]+)% (?:of )?([a-z]+)", question.lower()):
        for pattern, test in LIMITS:
            for m in pattern.finditer(sentence.lower()):
                near = sentence.lower()[max(0, m.start() - 25) : m.end() + len(thing) + 1]
                if thing in near:
                    fits = test(float(value), float(m[1]), float(m[2] or 0))
                    found.append((fits, f"this rule applies at {value}% {thing}" if fits else f"{value}% {thing} is outside this limit"))
    for value in re.findall(r"([\d.]+) tonnes", question.lower()):
        for pattern, test in WEIGHTS:
            for m in pattern.finditer(sentence.lower()):
                fits = test(float(value), float(m[1]))
                found.append((fits, f"this rule applies at {value} tonnes" if fits else f"{value} tonnes is outside this limit"))
    if not found:
        return None
    outside = [f for f in found if not f[0]]
    return outside[0] if outside else found[0]


OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def calculate(expression: str, allowed: list[float], steps: list[float] | None = None) -> float:
    """Evaluate + - * /, brackets, min() and max(). Every number must come from evidence or the question.

    10, 100 and 1000 are also allowed, for unit changes such as tonnes to quintals.
    In-between values are added to `steps`, so an answer may mention them.
    """
    known = allowed + [10, 100, 1000]

    def run(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return run(node.body)
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
            value = OPERATIONS[type(node.op)](run(node.left), run(node.right))
            if steps is not None:
                steps.append(round(value, 2))
            return value
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("min", "max") and node.args and not node.keywords:
            return (min if node.func.id == "min" else max)(run(a) for a in node.args)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if not any(abs(node.value - k) < 1e-9 for k in known):
                raise ValueError(f"{node.value:g} is not in the evidence")
            return float(node.value)
        raise ValueError("only + - * /, brackets, min and max are allowed")

    if len(expression) > 200:
        raise ValueError("the expression is too long")
    expression = expression.split("=")[0].replace("₹", "")  # small models add these
    text = NUMBER.sub(lambda m: m[0].replace(",", ""), expression).replace("×", "*").replace("÷", "/").replace("−", "-")
    try:
        value = round(run(ast.parse(text.strip(), mode="eval")), 2)
    except (SyntaxError, ZeroDivisionError) as e:
        raise ValueError("the expression could not be worked out") from e
    if value < 0:
        raise ValueError("it gives a negative amount")
    return value


def rupees(value: float) -> str:
    """Write a number the Indian way: 258600 becomes 2,58,600."""
    whole, _, part = f"{value:.2f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    head = re.sub(r"(?<=\d)(?=(?:\d\d)+$)", ",", head)
    return (f"{head},{tail}" if head else tail) + ("" if part == "00" else f".{part}")


def check_answer(answer: str, evidence_count: int, sources: list[str], results: list[float]) -> dict:
    """List the figures and citations in the answer that have no source."""
    cited = [int(n) for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer) for n in group.split(",")]
    plain = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", answer)
    plain = re.sub(r"(?m)^\s*\d+[.)]\s", " ", plain)  # numbered list markers
    known = [n for s in sources for n in numbers(s)] + results
    known += [float(round(r)) for r in results]
    known += [n * 10 for n in numbers(sources[0])]  # tonnes in the question, restated as quintals
    figures = numbers(plain)
    return {
        "figures": len(figures),
        "untraced": sorted({n for n in figures if not any(abs(n - k) < 0.011 for k in known)}),
        "citations": len(cited),
        "bad_citations": sorted({c for c in cited if not 1 <= c <= evidence_count}),
    }
