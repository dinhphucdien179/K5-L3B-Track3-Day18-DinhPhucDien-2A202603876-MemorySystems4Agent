from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from textwrap import shorten
from typing import TypedDict

from vi_text import find_known_locations, normalize_text, split_sentences


PROFILE_FIELDS = {
    "name": "Tên",
    "location": "Nơi ở hiện tại",
    "profession": "Nghề nghiệp hiện tại",
    "response_style": "Style trả lời mong muốn",
    "interests": "Mối quan tâm kỹ thuật",
    "favorite_drink": "Đồ uống yêu thích",
    "favorite_food": "Món ăn yêu thích",
    "pet": "Thú cưng",
}
_FIELD_BY_LABEL = {label: key for key, label in PROFILE_FIELDS.items()}


def estimate_tokens(text: str) -> int:
    return (len(text.strip()) + 3) // 4


def _profile_line(line: str) -> tuple[str | None, str]:
    label, _, value = line.removeprefix("- ").partition(": ")
    return _FIELD_BY_LABEL.get(label), value


def profile_facts(text: str) -> dict[str, str]:
    facts = {}
    for line in text.splitlines():
        key, value = _profile_line(line)
        if key and value:
            facts[key] = value
    return facts


def _fact_lines(facts: dict[str, str]) -> list[str]:
    return [f"- {label}: {facts[key]}" for key, label in PROFILE_FIELDS.items() if key in facts]


def _apply_updates(facts: dict[str, str], updates: dict[str, str]) -> None:
    for key, value in updates.items():
        if key == "response_style" and value.startswith(("còn ", "thêm ")) and key in facts:
            if value not in facts[key]:
                facts[key] += ", " + value
        else:
            facts[key] = value


@dataclass
class UserProfileStore:
    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        if not re.fullmatch(r"[\w-]+", user_id):
            raise ValueError("User ID chỉ được chứa chữ, số, gạch ngang và gạch dưới.")
        path = self.root_dir / user_id / "User.md"
        if not path.resolve().is_relative_to(self.root_dir.resolve()):
            raise ValueError("Đường dẫn hồ sơ nằm ngoài thư mục profiles.")
        return path

    def read_text(self, user_id: str) -> str:
        try:
            return self.path_for(user_id).read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""

    def write_text(self, user_id: str, content: str) -> Path:
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as directory:
            draft = Path(directory) / path.name
            draft.write_bytes(content.encode("utf-8"))
            draft.replace(path)
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        text = self.read_text(user_id)
        if not search_text or search_text not in text or search_text == replacement:
            return False
        self.write_text(user_id, text.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        try:
            return self.path_for(user_id).stat().st_size
        except FileNotFoundError:
            return 0

    def update_facts(self, user_id: str, updates: dict[str, str]) -> None:
        if not updates:
            return
        text = self.read_text(user_id)
        facts = profile_facts(text)
        updated = facts.copy()
        _apply_updates(updated, updates)
        if updated == facts:
            return
        notes = [line for line in text.splitlines() if _profile_line(line)[0] is None]
        lines = notes or ["# Hồ sơ người dùng", ""]
        self.write_text(user_id, "\n".join(lines + _fact_lines(updated)) + "\n")


_PERSON = r"(?:mình|tôi|tớ)"
_PATTERNS = {
    "name": rf"(?:{_PERSON} tên(?: là)?|tên (?:của )?{_PERSON} là)\s+",
    "location": (
        rf"(?:{_PERSON} (?:vẫn |hiện |đang )?(?:sinh sống |sống |chuyển (?:sang |đến )?sống )?(?:ở|tại)"
        rf"|hiện ở|nơi ở hiện tại (?:của {_PERSON} )?là|{_PERSON} (?:đã |vừa )?chuyển (?:đến|tới|về))\s+"
    ),
    "profession": (
        rf"(?:{_PERSON} (?:vẫn |đang )?làm(?: nghề)?|và (?:hiện |đang )làm"
        rf"|nghề(?: nghiệp)? (?:hiện tại |của {_PERSON} )?(?:vẫn )?là)\s+"
    ),
    "favorite_drink": rf"đồ uống (?:yêu thích|ưa thích)(?: của {_PERSON})? là\s+",
    "favorite_food": rf"món (?:ăn )?(?:yêu thích|ưa thích)(?: của {_PERSON})? là\s+",
    "pet": rf"{_PERSON} (?:đang |có )?nuôi\s+",
}
_INTEREST = re.compile(rf"{_PERSON} (?:đang |vẫn )?(?:quan tâm(?: nhiều)? (?:đến|tới)|thích)\s+", re.I)
_LOCATION_CHANGE = re.compile(
    r"\b(?:nơi ở|chỗ ở) (?:đã )?(?:đổi|cập nhật|chuyển) từ .+? sang (.+)", re.I,
)
_QUERY = re.compile(
    r"\?|\b(?:nhắc lại|nhớ lại xem|cho (?:mình|tôi) biết|tóm tắt.{0,12}về (?:mình|tôi))\b"
    r"|\b(?:phải không|đúng không|là gì|ở đâu|tên gì|như thế nào)[.!]?$", re.I,
)
_NOISE = re.compile(
    r"\b(?:nếu|giả sử|hay là|đi họp|đi công tác|câu đùa|nói đùa|đùa với|đừng (?:nói|lấy|nhắc)"
    rf"|không phải (?:là )?{_PERSON}|trước đây|từng sống|trước kia|lúc đầu)\b", re.I,
)
_RETRACTION = re.compile(
    r"(?:(?:đó|đấy|chỗ đó) )?chỉ (?:là |để )?(?:câu đùa|nói đùa|đi họp|nơi đi họp)", re.I,
)
_END_VALUE = re.compile(r",|\s+(?:chứ |dù |nhưng |vì |nữa\b|mỗi ngày\b|trong giai đoạn\b|và (?:đang |mình |tôi |hiện ))", re.I)
_STYLE = re.compile(r"(?:muốn (?:bạn |câu )?trả lời|hãy trả lời|muốn style trả lời|style trả lời.{0,20}giữ nguyên)\s*[: ]\s*", re.I)
_FIELD_QUERIES = {
    "name": r"\btên\b",
    "location": r"nơi (?:ở|.*sống)|ở đâu|sống (?:ở|tại)|(?:đang|còn|mình|tôi) ở|địa (?:chỉ|điểm)",
    "profession": r"nghề|công việc|làm gì",
    "response_style": r"style|kiểu trả lời|cách trả lời|phong cách|trả lời (?:như|thế)",
    "interests": r"quan tâm|sở thích|hứng thú",
    "favorite_drink": r"đồ uống|thức uống|thích uống",
    "favorite_food": r"món (?:ăn|ruột)|thích ăn",
    "pet": r"thú cưng|nuôi",
}


def _value(text: str) -> str:
    return _END_VALUE.split(text, maxsplit=1)[0].strip(" .!;:")


def _clause_updates(clause: str) -> dict[str, str]:
    updates = {}
    for key, pattern in _PATTERNS.items():
        match = re.search(pattern, clause, re.I)
        if not match:
            continue
        value = _value(clause[match.end():])
        if key == "location":
            places = find_known_locations(value)
            if places and places[0][1] == 0:
                value = places[0][0]
        if key == "profession":
            value = re.split(r"\s+(?:cho|với)\s+", value, maxsplit=1, flags=re.I)[0]
            if re.match(r"(?:việc|sạch|thêm)\b", value, re.I):
                continue
        if value:
            updates[key] = value
    change = _LOCATION_CHANGE.search(clause)
    if change:
        updates["location"] = _value(change[1])
    return updates


def extract_profile_updates(message: str) -> dict[str, str]:
    updates = {}
    for sentence in split_sentences(message):
        if _QUERY.search(sentence):
            continue
        # Split an explicit correction so that an old negated fact cannot win.
        parts = re.split(r"[,;]|\b(?:nhưng|chứ)\b", sentence, flags=re.I)
        clauses = [part.strip() for part in parts if part.strip()]
        for clause, following in zip(clauses, clauses[1:] + [""]):
            if _NOISE.search(clause) or _RETRACTION.match(following):
                continue
            updates.update(_clause_updates(clause))
            # A job change may omit the subject after the old job was named.
            change = re.search(r"\b(?:giờ|nay) (?:mình |tôi )?chuyển sang (.+)", clause, re.I)
            if change and re.search(r"\b(?:nghề|làm)\b", sentence, re.I):
                value = _value(change[1])
                if value and not re.match(r"(?:sống|ở)\b", value, re.I):
                    updates["profession"] = value

        # Preferences often contain a comma-separated list. Keep that list intact.
        style = _STYLE.search(sentence)
        if style and not _NOISE.search(sentence[:style.start()]):
            value = sentence[style.end():].strip(" .!:")
            if value:
                style_text = re.sub(r"\bngắn\b(?! gọn)", "ngắn gọn", value, flags=re.I)
                _apply_updates(updates, {"response_style": style_text})
        interests = _INTEREST.search(sentence)
        if interests and not _NOISE.search(sentence):
            value = sentence[interests.end():].strip(" .!")
            if value:
                updates["interests"] = value
    return updates


def offline_answer(message: str, facts: dict[str, str]) -> str:
    question = normalize_text(message)
    if not _QUERY.search(question):
        return "Mình đã ghi nhận."
    requested = [key for key, pattern in _FIELD_QUERIES.items() if re.search(pattern, question, re.I)]
    answers = [f"{PROFILE_FIELDS[key]}: {facts[key]}" for key in requested if key in facts]
    return ". ".join(answers) + "." if answers else "Mình chưa có thông tin này."


def recent_facts(messages: list[dict[str, str]]) -> dict[str, str]:
    facts = {}
    for item in messages:
        if item["role"] == "user":
            _apply_updates(facts, extract_profile_updates(item["content"]))
    return facts


def _merge_summary(previous: str, messages: list[dict[str, str]], max_items: int) -> str:
    facts = profile_facts(previous)
    _apply_updates(facts, recent_facts(messages))
    notes = [line for line in previous.splitlines() if line.startswith("• ")]
    for item in messages:
        excerpt = shorten(normalize_text(item["content"]), width=80, placeholder="…")
        note = f"• {item['role']}: {excerpt}"
        if excerpt and note not in notes:
            notes.append(note)
    # Facts have stable slots. Free-form context uses a small rolling window.
    facts = {key: shorten(value, width=120, placeholder="…") for key, value in facts.items()}
    return "\n".join(_fact_lines(facts) + (notes[-max_items:] if max_items > 0 else []))


def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    return _merge_summary("", messages, max_items)


class ThreadContext(TypedDict):
    messages: list[dict[str, str]]
    summary: str
    compactions: int


@dataclass
class CompactMemoryManager:
    threshold_tokens: int
    keep_messages: int
    state: dict[str, ThreadContext] = field(default_factory=dict)

    def append(self, thread_id: str, role: str, content: str) -> None:
        context = self.state.setdefault(thread_id, ThreadContext(messages=[], summary="", compactions=0))
        messages = context["messages"]
        messages.append({"role": role, "content": content})
        split = len(messages) - max(0, self.keep_messages)
        if split <= 0:
            return
        tokens = estimate_tokens(context["summary"]) + sum(estimate_tokens(m["content"]) for m in messages)
        if tokens > self.threshold_tokens:
            context["summary"] = _merge_summary(context["summary"], messages[:split], 6)
            context["messages"] = messages[split:]
            context["compactions"] += 1

    def context(self, thread_id: str) -> ThreadContext:
        return self.state.get(thread_id, ThreadContext(messages=[], summary="", compactions=0))

    def compaction_count(self, thread_id: str) -> int:
        return self.context(thread_id)["compactions"]


class ThreadIndex:
    """Resolve public thread IDs to per-user sessions; counters group by public ID."""

    def __init__(self) -> None:
        self.sessions: dict[str, dict[str, str]] = {}

    def key(self, user_id: str, thread_id: str) -> str:
        users = self.sessions.setdefault(thread_id, {})
        if user_id not in users:
            users[user_id] = json.dumps([user_id, thread_id], ensure_ascii=False)
        return users[user_id]

    def keys_for(self, thread_id: str):
        return self.sessions.get(thread_id, {}).values()
