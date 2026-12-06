import copy

from ctxd.proxy import text_of, user_query, with_memory_block

BLOCK = "<memory>\n- [fact] Uses an HP Omen\n</memory>"


def test_text_of_string():
    assert text_of("hello") == "hello"


def test_text_of_parts_keeps_text_and_skips_images():
    parts = [{"type": "text", "text": "what is"}, {"type": "image_url", "image_url": {"url": "x"}},
             {"type": "text", "text": "this?"}]
    assert text_of(parts) == "what is this?"


def test_text_of_junk_is_empty():
    assert text_of(None) == ""
    assert text_of(42) == ""
    assert text_of([None, "x", {"type": "text", "text": None}]) == ""


def test_user_query_takes_the_last_user_message():
    msgs = [{"role": "user", "content": "first"}, {"role": "assistant", "content": "ok"},
            {"role": "user", "content": [{"type": "text", "text": "  second  "}]},
            {"role": "assistant", "content": "tool says hi"}]
    assert user_query(msgs) == "second"


def test_user_query_empty_cases():
    assert user_query([]) == ""
    assert user_query([{"role": "system", "content": "be nice"}]) == ""


def test_user_query_is_capped():
    assert len(user_query([{"role": "user", "content": "a" * 5000}])) == 1000


def test_block_becomes_a_new_system_message_when_there_is_none():
    body = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}
    out = with_memory_block(body, BLOCK)
    assert out["messages"][0] == {"role": "system", "content": BLOCK}
    assert out["messages"][1] == {"role": "user", "content": "hi"}
    assert out["model"] == "m"


def test_block_is_appended_to_an_existing_system_message():
    body = {"messages": [{"role": "system", "content": "You are Hermes."}, {"role": "user", "content": "hi"}]}
    out = with_memory_block(body, BLOCK)
    assert len(out["messages"]) == 2  # merged, not a second system message
    assert out["messages"][0]["content"] == f"You are Hermes.\n\n{BLOCK}"


def test_existing_system_message_with_list_content():
    body = {"messages": [{"role": "system", "content": [{"type": "text", "text": "Be brief."}]}]}
    out = with_memory_block(body, BLOCK)
    assert out["messages"][0]["content"] == f"Be brief.\n\n{BLOCK}"


def test_empty_system_message_gets_just_the_block():
    out = with_memory_block({"messages": [{"role": "system", "content": ""}]}, BLOCK)
    assert out["messages"][0]["content"] == BLOCK


def test_empty_block_changes_nothing():
    body = {"messages": [{"role": "user", "content": "hi"}]}
    assert with_memory_block(body, "") is body


def test_missing_messages_key_is_safe():
    assert with_memory_block({"model": "m"}, BLOCK)["messages"] == [{"role": "system", "content": BLOCK}]


def test_callers_body_is_not_modified():
    body = {"messages": [{"role": "system", "content": "A"}, {"role": "user", "content": "hi"}]}
    before = copy.deepcopy(body)
    with_memory_block(body, BLOCK)
    assert body == before
