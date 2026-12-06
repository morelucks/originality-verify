from app.engine import similarity, ai_writing, scoring, segmentation as seg


SOURCE = ("This study examines the adoption of solar home systems among households in Nigeria. "
          "We surveyed 300 households across three states in the north of the country. "
          "Results show that cost, not awareness, is the primary barrier to adoption.")


def test_sentence_segmentation():
    sents = seg.sentences("Hello world this is one. Here is another sentence! And a third one here?")
    assert len(sents) == 3


def test_shingles():
    sh = seg.shingles(["a", "b", "c", "d", "e"], 4)
    assert ("a", "b", "c", "d") in sh and ("b", "c", "d", "e") in sh and len(sh) == 2


def test_cosine_identical():
    v = seg.tf_vector(["solar", "energy", "solar"])
    assert seg.cosine(v, seg.tf_vector(["solar", "solar", "energy"])) > 0.99


def test_verbatim_match_detected():
    copy = SOURCE + " Some entirely original tail sentence about something else entirely here."
    res = similarity.analyze(copy, [("Solar Study", SOURCE)])
    assert res["verbatim_score"] > 0
    assert any(m["match_type"] == "verbatim" for m in res["matches"])


def test_paraphrase_match_detected():
    para = ("An examination was carried out of solar home system uptake among Nigerian households. "
            "The survey covered 300 homes in three northern states. "
            "Findings indicate that cost rather than awareness is the main adoption barrier. "
            "A completely unrelated sentence about the history of Icelandic sheep farming follows.")
    res = similarity.analyze(para, [("Solar Study", SOURCE)])
    assert any(m["match_type"] == "paraphrase" for m in res["matches"])


def test_no_match_for_unrelated():
    other = ("Deep sea vents host ecosystems independent of sunlight for their energy. "
             "Chemosynthetic bacteria form the base of that food web instead of plants. "
             "Researchers first documented these communities near the Galapagos rift. "
             "Tube worms there harbor the bacteria in specialized organs called trophosomes.")
    res = similarity.analyze(other, [("Solar Study", SOURCE)])
    assert res["similarity_score"] < 5


def test_bands():
    assert scoring.band_for(15) == "GREEN"
    assert scoring.band_for(25) == "AMBER"
    assert scoring.band_for(45) == "RED"


def test_overall_band_ai_advisory():
    band, detail = scoring.overall_band(10, 95, ai_threshold=None)
    assert band == "GREEN" and detail["ai_advisory"] is True


def test_overall_band_ai_enforced():
    band, _ = scoring.overall_band(10, 95, ai_threshold=80)
    assert band == "RED"


def test_ai_score_machine_text():
    machine = ("It is important to note that in today's world, renewable energy plays a crucial role in "
               "fostering sustainable development. Furthermore, it is essential to delve into the myriad of "
               "challenges that communities navigate. Moreover, a holistic approach underscores the value of "
               "robust frameworks. In conclusion, cutting-edge technology paves the way for progress.")
    res = ai_writing.ai_writing_score(machine)
    assert res["ai_score"] > 20
    assert any("stock-phrase" in s or "uniform" in s for s in res["signals"])


def test_ai_score_human_text():
    human = ("Grandpa built the fence in 1962, badly. It leaned. He knew it leaned. "
             "Every third post listed like a drunk after payday and the wire sagged between them. "
             "We fixed it one August with mixed results. Half still stands. The dogs go under it anyway. "
             "A proper job would have meant new posts, money, and a week we did not have.")
    res = ai_writing.ai_writing_score(human)
    assert res["ai_score"] < 15
