from __future__ import annotations

from dataclasses import astuple, dataclass, replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import unicodedata

from tabulate import tabulate

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def _matched_count(answer: str, expected: list[str]) -> int:
    normalized = unicodedata.normalize("NFC", answer).casefold()
    return sum(unicodedata.normalize("NFC", value).casefold() in normalized for value in expected)


def recall_points(answer: str, expected: list[str]) -> float:
    count = _matched_count(answer, expected)
    if not count:
        return 0.0
    return 1.0 if count == len(expected) else 0.5


def heuristic_quality(answer: str, expected: list[str]) -> float:
    return 5 * _matched_count(answer, expected) / len(expected) if expected else 0.0


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    users = {conversation["user_id"] for conversation in conversations}
    initial_bytes = sum(agent.memory_file_size(user) for user in users)
    threads = []
    recall_total = quality_total = 0.0
    questions = 0

    for index, conversation in enumerate(conversations):
        user = conversation["user_id"]
        training = f"train-{index}"
        threads.append(training)
        for message in conversation["turns"]:
            agent.reply(user, training, message)

        for number, item in enumerate(conversation["recall_questions"]):
            thread = f"recall-{index}-{number}"
            threads.append(thread)
            answer = agent.reply(user, thread, item["question"])["response"]
            recall_total += recall_points(answer, item["expected_contains"])
            quality_total += heuristic_quality(answer, item["expected_contains"])
            questions += 1

    return BenchmarkRow(
        agent_name=agent_name,
        agent_tokens_only=sum(agent.token_usage(thread) for thread in threads),
        prompt_tokens_processed=sum(agent.prompt_token_usage(thread) for thread in threads),
        recall_score=recall_total / questions if questions else 0.0,
        response_quality=quality_total / questions if questions else 0.0,
        memory_growth_bytes=sum(agent.memory_file_size(user) for user in users) - initial_bytes,
        compactions=sum(agent.compaction_count(thread) for thread in threads),
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    headers = ["Agent", "Agent tokens only", "Prompt tokens processed", "Cross-session recall",
               "Response quality", "Memory growth (bytes)", "Compactions"]
    return tabulate([astuple(row) for row in rows], headers=headers, tablefmt="github", floatfmt=".3f")


def main() -> None:
    config = load_config(Path(__file__).resolve().parents[2])
    suites = [
        ("Standard", "conversations.json"),
        ("Long-Context Stress", "advanced_long_context.json"),
    ]
    for title, filename in suites:
        conversations = load_conversations(config.data_dir / filename)
        with TemporaryDirectory() as directory:
            suite = replace(config, state_dir=Path(directory))
            rows = [
                run_agent_benchmark("Baseline", BaselineAgent(suite, force_offline=True), conversations, suite),
                run_agent_benchmark("Advanced", AdvancedAgent(suite, force_offline=True), conversations, suite),
            ]
        print(f"## {title}\n")
        print(format_rows(rows))
        print()


if __name__ == "__main__":
    main()
