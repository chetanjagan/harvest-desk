import pytest

from harvest.checks import calculate, check_answer, compare_limits, numbers, rupees, sentences

def test_sentences_keep_decimals_together_and_skip_blank_lines():
    text = "Limit is 14.0% here. Open trucks are not allowed.\n\n---\n- Pay ₹30\n"
    assert [text[a:b] for a, b in sentences(text)] == ["Limit is 14.0% here.", "Open trucks are not allowed.", "- Pay ₹30"]


def test_arithmetic():
    assert calculate("(2,200 - (15.5 - 14.0) * 30) * 12 * 10", [2200, 15.5, 14, 30, 12]) == 258600


def test_arithmetic_ignores_rupee_signs_and_solved_answers():
    assert calculate("₹2,200 * 12 * 10 = 999", [2200, 12]) == 264000


@pytest.mark.parametrize("expression", ["2200 * 7", "2200 * 12%", "__import__('os')", "2200 ** 9", "2200 / (12 - 12)", "2200 -"])
def test_unsafe_or_unsupported_arithmetic_is_refused(expression):
    with pytest.raises(ValueError):
        calculate(expression, [2200, 12, 9])


def test_answer_check_reads_indian_commas_and_flags_strays():
    good = check_answer("You get ₹2,58,600 [1].", 1, ["12 tonnes"], [258600.0])
    assert good["untraced"] == [] and good["bad_citations"] == []
    bad = check_answer("You get ₹999 [4].", 1, ["12 tonnes"], [258600.0])
    assert bad["untraced"] == [999.0] and bad["bad_citations"] == [4]


@pytest.mark.parametrize("asked, rule, fits", [
    ("soybean at 11.5% moisture and 1% foreign matter", "Soybean is Grade A when moisture is 12.0% or lower and foreign matter is 2% or lower.", True),
    ("soybean at 11.5% moisture", "Soybean is Grade B when moisture is above 12.0% and up to 13.5%.", False),
    ("maize at 15% moisture", "Maize between 14.0% and 16.0% moisture must be sold or dried within 10 days.", True),
    ("maize at 15% moisture", "Maize at 14.0% moisture or lower can be stored for up to 6 months.", False),
    ("maize at 15.5% moisture", "deduct ₹30 per quintal for each percentage point of moisture above 14.0%.", True),
    ("maize at 15.5% moisture", "Maize is Grade B when moisture is above 14.0% and up to 16.0%, or when broken kernels are above 3% and up to 6%.", True),
])
def test_limits_are_compared_by_code(asked, rule, fits):
    assert compare_limits(asked, rule)[0] is fits


def test_nothing_to_compare():
    assert compare_limits("maize at 15% moisture", "Open trucks are not allowed.") is None
    assert compare_limits("How low can the price go?", "Lower the price by at most 4%.") is None


def test_minimum_charge_and_negative_amounts():
    assert calculate("max(3,500, 32 * 90)", [3500, 32, 90]) == 3500
    assert calculate("max(3500,32*90)", [3500, 32, 90]) == 3500
    assert numbers("₹2,58,600 and 3500,32 or 14.0%") == [258600, 3500, 32, 14]
    with pytest.raises(ValueError, match="negative"):
        calculate("13 - 12 * 80", [13, 12, 80])


def test_indian_number_format():
    assert [rupees(n) for n in (45, 2155, 258600, 14000000, 1.5)] == ["45", "2,155", "2,58,600", "1,40,00,000", "1.50"]
