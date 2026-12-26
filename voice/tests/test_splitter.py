from adam_voice.splitter import ClauseSplitter


def split(text, step=3):
    s, out = ClauseSplitter(), []
    for i in range(0, len(text), step):
        out += s.feed(text[i:i + step])
    return out + s.flush()


def test_first_chunk_leaves_at_the_first_comma():
    s = ClauseSplitter()
    assert s.feed("Sure, ") == ["Sure,"]


def test_later_chunks_are_whole_sentences():
    assert split("Sure, it is Tokyo, a large city. It is in Japan.") == [
        "Sure,", "it is Tokyo, a large city.", "It is in Japan."]


def test_long_opening_without_punctuation_is_cut_at_a_word():
    first = split("The answer to that particular question depends on several things.")[0]
    assert len(first) <= 30 and "The answer to that particular question".startswith(first)


def test_decimals_and_abbreviations_stay_together():
    assert split("Yes. Pi is about 3.14 and Dr. Lee knows e.g. that. Done.") == [
        "Yes.", "Pi is about 3.14 and Dr. Lee knows e.g. that.", "Done."]


def test_markdown_and_emoji_are_not_spoken():
    assert split("**Hello** there 😊.\n\n- `one`") == ["Hello there.", "one"]


def test_nothing_speakable_gives_nothing():
    assert split("  😊 ** ") == []


def test_forced_cut_does_not_end_on_a_linking_word():
    assert split("Place the egg in a pot of cold water.")[0] == "Place the egg in a pot"
    assert split("The sky appears blue because sunlight scatters.")[0] == "The sky appears blue"


def test_second_chunk_stays_short_enough_to_synthesize_in_time():
    chunks = split("Sure, place the egg in a pot of cold water, bring it to a boil, then turn off "
                   "the heat and let it sit for about ten minutes before cooling.")
    assert len(chunks[1]) <= 70


def test_forced_cut_never_splits_a_time_or_a_number():
    for text in ("It is currently 3:13 AM on Sunday, December 27th.",
                 "There are about 1,000,000 people living there today."):
        chunks = split(text)
        assert " ".join(chunks) == text, chunks
