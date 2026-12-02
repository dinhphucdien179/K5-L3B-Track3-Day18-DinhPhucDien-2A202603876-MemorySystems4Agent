from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import LabConfig, load_config
from memory_store import CompactMemoryManager, UserProfileStore, estimate_tokens


def make_config(tmp_path: Path) -> LabConfig:
    return replace(
        load_config(tmp_path),
        state_dir=tmp_path / "memory",
        live_mode=False,
        compact_threshold_tokens=80,
        compact_keep_messages=2,
    )


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    store = UserProfileStore(tmp_path / "profiles")
    assert store.read_text("linh") == ""
    store.write_text("linh", "Hẹn ở Vinh, từ Vinh đi tiếp.")
    store.write_text("chi", "Chi sống tại Quy Nhơn.")
    assert store.edit_text("linh", "Vinh", "Hội An")
    assert not store.edit_text("linh", "Pleiku", "Kon Tum")

    reopened = UserProfileStore(store.root_dir)
    expected = "Hẹn ở Hội An, từ Vinh đi tiếp."
    assert reopened.read_text("linh") == expected
    assert reopened.file_size("linh") == len(expected.encode("utf-8"))
    assert reopened.read_text("chi") == "Chi sống tại Quy Nhơn."


def test_compact_trigger(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    memory = CompactMemoryManager(config.compact_threshold_tokens, config.compact_keep_messages)
    memory.append("bep", "user", "Tôi tên là Thảo Vy.")
    memory.append("vuon", "user", "Tưới cây lúc chiều mát.")
    for number in range(10):
        memory.append("bep", "user", f"Mẻ bánh {number}. " + "Bột đang nghỉ trong tủ mát. " * 15)
    memory.append("bep", "assistant", "Bánh đã nở.")
    memory.append("bep", "user", "Lấy bánh ra nhé.")

    context = memory.context("bep")
    assert context["messages"] == [
        {"role": "assistant", "content": "Bánh đã nở."},
        {"role": "user", "content": "Lấy bánh ra nhé."},
    ]
    assert memory.compaction_count("bep") >= 2
    assert "Thảo Vy" in context["summary"]
    assert memory.context("vuon") == {
        "messages": [{"role": "user", "content": "Tưới cây lúc chiều mát."}],
        "summary": "",
        "compactions": 0,
    }


def test_cross_session_recall(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    question = "Tên mình và nơi mình đang sống là gì?"
    for agent in (baseline, advanced):
        agent.reply("an", "sang", "Mình tên là An Chi. Mình sống ở Hội An.")
        agent.reply("an", "sang", "Mình không còn ở Hội An, giờ mình chuyển sang sống ở Quy Nhơn.")
        agent.reply("an", "sang", "Mình sống ở Seoul, nhưng đó chỉ là câu đùa.")
        agent.reply("an", "sang", "Mình còn ở Hội An không?")
        # Identical thread labels from two people must still isolate their messages.
        assert "An Chi" not in agent.reply("mai", "sang", question)["response"]
        agent.reply("mai", "sang", "Mình tên là Mai Hạ. Mình sống ở Vinh.")
        answer = agent.reply("an", "sang", question)["response"]
        assert "An Chi" in answer and "Quy Nhơn" in answer
        assert "Mai Hạ" not in answer and "Hội An" not in answer

    assert "An Chi" not in baseline.reply("an", "toi", question)["response"]
    restarted = AdvancedAgent(config, force_offline=True)
    profile = restarted.profile_store.read_text("an")
    answer = restarted.reply("an", "toi", question)["response"]
    for text in (profile, answer):
        assert "An Chi" in text and "Quy Nhơn" in text
        assert all(value not in text for value in ("Hội An", "Mai Hạ", "Seoul"))


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    turns = ["Tôi tên là Bình Minh."]
    turns.extend(
        f"Đợt khảo sát {index}. " + "Mặt nước phẳng và ít gió, có thể đọc thước. " * 12
        for index in range(24)
    )
    turns.append("Tên tôi là gì?")
    for agent in (baseline, advanced):
        total = 0
        for message in turns:
            reply = agent.reply("minh", "thuy-van", message)
            total += estimate_tokens(message) + estimate_tokens(reply["response"])
        assert "Bình Minh" in reply["response"]
        assert agent.token_usage("thuy-van") == total

    assert advanced.compaction_count("thuy-van") > 0
    assert 0 < advanced.prompt_token_usage("thuy-van") < baseline.prompt_token_usage("thuy-van")
