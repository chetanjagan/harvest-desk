"""Small models send messy replies. These are the ways seen or expected in practice."""
import json

import pytest

from harvest.agents import SearchPlan, Verdict, choose_evidence, dropped_result, needs_a_sum, recall, trusted_rewrite
from harvest.ollama import read_json, strict_schema

SUM = {"label": "Total", "expression": "2 * 10"}


def test_reply_cut_off_midway_keeps_the_complete_sums():
    whole = json.dumps({"finding": "x", "calculations": [SUM, SUM], "answered": "fully"})
    verdict = read_json(whole[: whole.rindex('"expression"')], Verdict)
    assert len(verdict.calculations) == 1 and verdict.answered == "partly"


def test_rambling_first_field_is_survivable():
    assert read_json('{"finding": "on and on and on', Verdict).calculations == []


def test_long_lists_and_code_fences_are_accepted():
    verdict = read_json("```json\n" + json.dumps({"calculations": [SUM] * 9}) + "\n```", Verdict)
    assert len(verdict.calculations) == 9
    assert len(read_json(json.dumps({"question": "q", "queries": list("abcdef")}), SearchPlan).queries) == 6


@pytest.mark.parametrize("text", ["", "Sorry, I can't.", '{"calculations": "none"}'])
def test_useless_replies_raise(text):
    with pytest.raises(ValueError):
        read_json(text, Verdict)


def test_schema_requires_every_field():
    schema = strict_schema(Verdict)
    assert set(schema["required"]) == set(Verdict.model_fields)
    assert set(schema["$defs"]["Calculation"]["required"]) == {"label", "expression"}


MAIZE = {"question": "I have 12 tonnes of maize at 15.5% moisture and we agreed ₹2,200 per quintal. What grade is it and what will I be paid?", "answer": "Grade B."}
LOAD = "I have 12 tonnes of maize at 15.5% moisture. "


def test_follow_ups_recall_the_details():
    """llama3.2:1b lost the moisture in the first and re-asked the old question in the second."""
    store, truck = "How long can I store that maize?", "Which truck do I need for that load, and what does it cost per kilometre?"
    assert recall(store, [MAIZE]) == LOAD + store
    assert recall(truck, [MAIZE, {"question": store, "answer": ""}]) == LOAD + truck
    assert "₹2,200" in recall("What would I be paid if that moisture was 14.5%?", [MAIZE])


def test_new_topics_and_first_questions_are_left_alone():
    assert recall("What is the maize price in Chicago today?", [MAIZE]) == "What is the maize price in Chicago today?"
    assert recall("What grade is it?", []) == "What grade is it?"
    paddy = {"question": "What grade is paddy at 16% moisture?", "answer": "B"}
    assert "paddy at 16% moisture" in recall("How much is deducted for it?", [MAIZE, paddy])


def test_translated_question_cannot_change_the_figures():
    asked = "15.5% पर ग्रेड क्या है?"
    assert trusted_rewrite("What is the grade at 15.5%?", asked, []) == "What is the grade at 15.5%?"
    assert trusted_rewrite("What is the grade at 13%?", asked, []) == asked


def test_recalled_details_pick_the_right_rules():
    """The passages behind both wrong answers, now with the recalled question."""
    rows = [{"quote": q, "passage_id": "p"} for q in (
        "Maize at 14.0% moisture or lower can be stored for up to 6 months in a ventilated warehouse.",
        "Maize between 14.0% and 16.0% moisture must be sold or dried within 10 days, because mould can start.",
        "A small truck carries up to 7 tonnes and costs ₹32 per kilometre.",
        "A medium truck carries up to 16 tonnes and costs ₹48 per kilometre.")]
    kept, _ = choose_evidence([1, 2, 3, 4], rows, [], recall("How long can I store that maize?", [MAIZE]))
    assert [e["quote"] for e in kept] == [rows[1]["quote"], rows[3]["quote"]]


def test_evidence_drops_rules_that_do_not_fit_and_adds_a_minimum_charge():
    """Both seen with qwen2.5:3b."""
    def rows(*quotes):
        return [{"quote": q, "passage_id": "p"} for q in quotes]

    grades = rows("Soybean is Grade A when moisture is 12.0% or lower.", "Soybean is Grade B when moisture is above 12.0% and up to 13.5%.")
    kept, dropped = choose_evidence([1, 2], grades, [], "What grade is soybean at 11.5% moisture?")
    assert [e["quote"] for e in kept] == [grades[0]["quote"]] and "outside" in dropped[0]["why"]
    trucks = rows("A small truck costs ₹32 per kilometre.", "Every trip has a minimum charge of ₹3,500.")
    assert len(choose_evidence([1], trucks, [], "Cost of a small truck for 90 kilometres?")[0]) == 2


def test_when_a_sum_is_expected():
    assert needs_a_sum("I have 12 tonnes of maize at 15.5% moisture and we agreed ₹2,200 per quintal. What grade is it and what will I be paid?")
    assert not needs_a_sum("What grade is maize at 15% moisture?")
    assert not needs_a_sum("What is the maize price in Chicago today?")


def test_dropped_result_accepts_either_way_of_writing_it():
    results = [{"label": "Price", "result": 2155.0}, {"label": "Total", "result": 258600.0}]
    assert dropped_result("You get ₹2,58,600.", results) is None
    assert dropped_result("You get ₹258,600.", results) is None
    assert dropped_result("You get ₹2,155 per quintal.", results)["label"] == "Total"
    assert dropped_result("No sums here.", []) is None
