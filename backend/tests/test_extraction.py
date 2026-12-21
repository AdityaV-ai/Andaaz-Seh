from __future__ import annotations

import pytest
from conftest import ALOO_GOBHI

from andaaz.extraction.offline_extractor import OfflineExtractor
from andaaz.extraction.postprocess import finalize
from andaaz.extraction.quote_check import normalize, quote_in_transcript
from andaaz.extraction.vague_quantities import match_vague, prompt_guidance
from andaaz.schema import ApproxRange, ExtractedIngredient, ExtractedRecipe, ExtractedStep, Quantity

DAL_HI = (
    "आज हम दाल तड़का बनाएंगे। एक कटोरी तुअर दाल को धो कर तीन सीटी तक उबाल लो। "
    "फिर एक चम्मच घी गरम करो, उसमें जीरा और चुटकी भर हींग डालो। "
    "जब जीरा चटकने लगे तब लहसुन डालो और सुनहरा होने तक भूनो। नमक स्वाद अनुसार डालो।"
)
CHAI_EN = (
    "Today we are making masala chai. Boil one cup of water with an inch of ginger, crushed. "
    "Add two teaspoons of sugar and a little tea leaves. Then add half cup milk and let it boil "
    "until it turns a deep brown colour. Strain and serve hot."
)


def run(text: str):
    return finalize(OfflineExtractor().extract(text), text, ["hi-IN"], "offline-rules")


def by_name(recipe):
    return {i.name: i for i in recipe.ingredients}


class TestQuoteCheck:
    def test_exact_and_punctuation_insensitive(self):
        t = normalize("Pyaaz ko sunehra hone tak bhuno, lagbhag paanch minute.")
        assert quote_in_transcript("pyaaz ko SUNEHRA hone tak bhuno", t)
        assert quote_in_transcript("bhuno lagbhag paanch minute", t)

    def test_devanagari(self):
        assert quote_in_transcript("चुटकी भर हींग", normalize(DAL_HI))

    def test_rejects_invented_text(self):
        assert not quote_in_transcript("add two cups of cream", normalize(ALOO_GOBHI))
        assert not quote_in_transcript("", normalize(ALOO_GOBHI))

    def test_tolerates_one_dropped_filler_word_in_long_quote(self):
        t = normalize("then you add the chopped onions um and fry them until they are golden brown")
        assert quote_in_transcript("then you add the chopped onions and fry them until they are golden brown", t)

    def test_short_quote_must_be_exact(self):
        assert not quote_in_transcript("add onions fry", normalize("add the onions and fry"))


class TestVague:
    @pytest.mark.parametrize("text,key", [
        ("thoda sa namak", "little"), ("ek chutki hing", "pinch"), ("namak swaad anusaar", "to_taste"),
        ("ek mutthi poha", "handful"), ("थोड़ा सा नमक", "little"), ("a pinch of salt", "pinch"),
    ])
    def test_matches(self, text, key):
        found = match_vague(text)
        assert found and found[0].key == key

    def test_prompt_guidance_lists_every_amount(self):
        g = prompt_guidance()
        assert "pinch" in g and "to_taste" in g


class TestOfflineExtractor:
    def test_hinglish_recipe(self):
        r = run(ALOO_GOBHI)
        ing = by_name(r)
        assert r.dish_name == "Aloo gobhi"
        assert r.servings_stated == "chaar logon"
        assert ing["Potato"].quantity.approx == ApproxRange(min=2, max=2, unit="piece")
        assert not ing["Potato"].needs_confirmation
        assert ing["Salt"].quantity.text == "thoda sa" and ing["Salt"].needs_confirmation
        assert ing["Turmeric"].quantity.text == "chutki bhar"
        assert ing["Oil"].quantity.text == "do chammach" and ing["Oil"].needs_confirmation  # spoon is ambiguous
        assert ing["Cumin seeds"].quantity.text is None and ing["Cumin seeds"].needs_confirmation
        assert [s.cue.type.value for s in r.steps if s.cue] == ["sound", "look", "feel"]
        assert r.steps[2].duration_hint == "paanch minute"
        assert r.steps[2].cue.text == "Pyaaz ko sunehra hone tak", "Hindi post-positional 'tak' (until) bounds the cue"
        assert all(i.quote_verified for i in r.ingredients) and all(s.quote_verified for s in r.steps)
        assert not any("chahiye" in s.instruction for s in r.steps), "ingredient list is not a step"

    def test_devanagari_recipe(self):
        r = run(DAL_HI)
        ing = by_name(r)
        assert r.dish_name == "दाल तड़का"
        assert "Dal" not in ing, "the dish name is not an ingredient"
        assert ing["Toor dal"].quantity.approx.unit == "katori"
        assert ing["Asafoetida"].quantity.text == "चुटकी भर"
        assert ing["Salt"].quantity.text == "स्वाद अनुसार" and ing["Salt"].quantity.approx is None
        assert r.steps[0].duration_hint == "तीन सीटी"
        assert any(s.cue and s.cue.text == "जब जीरा चटकने लगे" for s in r.steps)

    def test_english_recipe_is_precise(self):
        r = run(CHAI_EN)
        ing = by_name(r)
        assert r.dish_name == "Masala chai"
        # Regression (round 002): "making X for four people" kept the servings in the dish name.
        assert run("Today we are making aloo gobhi for four people. Heat oil.").dish_name == "Aloo gobhi"
        assert ing["Sugar"].quantity.approx == ApproxRange(min=2, max=2, unit="tsp")
        assert ing["Milk"].quantity.approx == ApproxRange(min=0.5, max=0.5, unit="cup")
        # Regression (round 002, found via Whisper): "half a cup" was read as "a cup" = 1 cup.
        r2 = run("Then add half a cup of milk and boil it. Add one and a half cups of water.")
        assert by_name(r2)["Milk"].quantity.approx == ApproxRange(min=0.5, max=0.5, unit="cup")
        assert by_name(r2)["Water"].quantity.approx == ApproxRange(min=1.5, max=1.5, unit="cup")
        assert ing["Tea leaves"].quantity.text == "a little"
        assert r.steps[2].cue.text == "until it turns a deep brown colour"

    def test_non_recipe_text_finds_nothing(self):
        r = run("Hello, this is just a test of the microphone, nothing else to say here today.")
        assert r.ingredients == [] and r.steps == []


class TestFinalizeHonestyRules:
    def _extracted(self, quantity: Quantity, needs: bool, quote="do chammach tel") -> ExtractedRecipe:
        return ExtractedRecipe(
            ingredients=[ExtractedIngredient(name="Oil", quantity=quantity, needs_confirmation=needs, source_quote=quote)],
            steps=[ExtractedStep(order=2, instruction="b", source_quote="garam karo"),
                   ExtractedStep(order=1, instruction="a", source_quote="do chammach tel")],
        )

    def test_range_without_spoken_amount_is_dropped(self):
        r = finalize(self._extracted(Quantity(approx=ApproxRange(min=1, max=2, unit="tbsp")), False),
                     "do chammach tel garam karo", [], "x")
        assert r.ingredients[0].quantity.approx is None and r.ingredients[0].needs_confirmation

    def test_estimated_range_with_assumption_is_kept_and_flagged(self):
        q = Quantity(
            text=None,
            approx=ApproxRange(min=1, max=2, unit="tbsp"),
            assumption="Estimated for ~4 servings (not stated in the source)",
        )
        r = finalize(self._extracted(q, False), "do chammach tel garam karo", [], "x")
        assert r.ingredients[0].quantity.approx == ApproxRange(min=1, max=2, unit="tbsp")
        assert r.ingredients[0].quantity.assumption is not None
        assert r.ingredients[0].needs_confirmation

    def test_assumption_forces_confirmation(self):
        q = Quantity(text="do chammach", approx=ApproxRange(min=2, max=2, unit="tbsp"), assumption="spoon = tbsp")
        r = finalize(self._extracted(q, False), "do chammach tel garam karo", [], "x")
        assert r.ingredients[0].needs_confirmation

    def test_vague_text_forces_confirmation(self):
        q = Quantity(text="thoda sa", approx=ApproxRange(min=0.5, max=1, unit="tsp"))
        r = finalize(self._extracted(q, False, quote="thoda sa tel"), "thoda sa tel", [], "x")
        assert r.ingredients[0].needs_confirmation

    def test_unverified_quote_is_flagged_and_reported(self):
        q = Quantity(text="2 tbsp", approx=ApproxRange(min=2, max=2, unit="tbsp"))
        r = finalize(self._extracted(q, False, quote="two tablespoons of olive oil"), "do chammach tel garam karo", [], "x")
        assert not r.ingredients[0].quote_verified
        assert any("Oil" in a for a in r.ambiguities)

    def test_steps_sorted_and_renumbered_with_ids(self):
        r = finalize(self._extracted(Quantity(), True), "do chammach tel garam karo", ["hi-IN"], "x")
        assert [(s.id, s.order, s.instruction) for s in r.steps] == [("s1", 1, "a"), ("s2", 2, "b")]
        assert r.ingredients[0].id == "i1" and r.languages == ["hi-IN"] and r.extractor == "x"

    def test_range_is_ordered(self):
        assert ApproxRange(min=3, max=1, unit="tsp") == ApproxRange(min=1, max=3, unit="tsp")
