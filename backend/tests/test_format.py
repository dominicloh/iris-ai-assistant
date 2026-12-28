"""Commands stay exact, and Chinese text stays with its English meaning (no Supabase or OpenAI needed)."""
import types

import pytest

import rag

RECORD_TEXT = ("Type `./update.sh` and press Enter. If it says 'Permission denied', run `sudo chmod +x ./update.sh` first. "
               "Open the 桌面 (Desktop) folder.")


def test_cleanup_keeps_the_space_before_a_dotted_path():
    assert rag.without_inline_ids("run sudo chmod +x ./update.sh again") == "run sudo chmod +x ./update.sh again"
    assert rag.without_inline_ids("open .bashrc now") == "open .bashrc now"
    assert rag.without_inline_ids("That is all .") == "That is all."  # a stray space before a full stop is still tidied


def test_restore_commands_puts_back_the_record_wording():
    records = [{"id": "KIOSK-1", "text": RECORD_TEXT}]
    slipped = "Run `sudo chmod +x./update.sh`, then `./update.sh`."
    assert rag.restore_commands(slipped, records) == "Run `sudo chmod +x ./update.sh`, then `./update.sh`."
    assert rag.restore_commands("Use `another thing` here.", records) == "Use `another thing` here."
    assert rag.restore_commands("No commands here.", records) == "No commands here."


def run_answer(monkeypatch, tmp_path, points):
    seen = {}

    class Client:
        embeddings = types.SimpleNamespace(create=lambda model, input: types.SimpleNamespace(
            data=[types.SimpleNamespace(embedding=[1.0, float(i)], index=i)
                  for i, _ in enumerate(input if isinstance(input, list) else [input])]))

        @staticmethod
        def parse(**kw):
            seen["prompt"] = kw["input"][0]["content"]
            return types.SimpleNamespace(output_parsed=rag.GroundedAnswer(
                answer_type="record_based", reply_style="walkthrough", answer="Use `update.sh` in the 桌面 (Desktop) folder.",
                record_points=points, suggestions=[], follow_up_question="", source_ids=["KIOSK-1"]))

        responses = types.SimpleNamespace(parse=parse)

    monkeypatch.setattr(rag, "load_records", lambda: [{"id": "KIOSK-1", "title": "t", "text": RECORD_TEXT, "images": []}])
    monkeypatch.setattr(rag, "CACHE_FILE", tmp_path / "cache.json")
    rag._MEMORY_VECTORS.clear()
    return rag.answer_question("how do I update?", Client()), seen["prompt"]


def test_answer_keeps_commands_exact_even_if_the_model_slips(monkeypatch, tmp_path):
    points = ["Type `./update.sh` and press Enter.", "If it says Permission denied, run `sudo chmod +x./update.sh` first."]
    result, _ = run_answer(monkeypatch, tmp_path, points)
    assert result["record_points"][0] == "Type `./update.sh` and press Enter."
    assert result["record_points"][1] == "If it says Permission denied, run `sudo chmod +x ./update.sh` first."
    assert "桌面 (Desktop)" in result["answer"]


def test_a_correct_command_is_not_damaged_by_the_cleanup(monkeypatch, tmp_path):
    result, _ = run_answer(monkeypatch, tmp_path, ["Run `sudo chmod +x ./update.sh`, then `./update.sh` again."])
    assert result["record_points"] == ["Run `sudo chmod +x ./update.sh`, then `./update.sh` again."]


def test_the_model_is_told_to_use_backticks_chinese_brackets_and_every_step(monkeypatch, tmp_path):
    _, prompt = run_answer(monkeypatch, tmp_path, ["One."])
    assert "single backticks" in prompt and "sudo chmod +x ./update.sh" in prompt
    assert "中文 (English)" in prompt and "桌面 (Desktop)" in prompt
    assert "never merge or skip steps" in prompt
