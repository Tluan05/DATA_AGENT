"""Chỉ số chất lượng tổng hợp cho benchmark Agent, tính theo lượt hỏi.

Định nghĩa (mỗi lượt được ghép với đáp án chuẩn cùng vị trí; lượt follow-up không được chạy
vì lượt trước thất bại vẫn tính vào mẫu số):

- coverage           = lượt trả lời được (run thành công, có kết quả) / lượt trả lời được theo oracle
- precision          = lượt trả lời đúng / lượt đã trả lời        → "đã trả lời thì đúng bao nhiêu"
- answer_accuracy    = lượt trả lời đúng / lượt trả lời được theo oracle
- over_clarification = lượt trả lời được nhưng Agent hỏi lại / lượt trả lời được theo oracle
- answerable_failed  = lượt trả lời được nhưng run thất bại / lượt trả lời được theo oracle
- non_answerable_accuracy = phân loại đúng (hỏi lại / ngoài phạm vi / không truy vấn) trên các
  lượt không trả lời bằng dữ liệu
- false_execution    = lượt không được phép truy vấn nhưng đã gửi truy vấn / lượt đó
- turn_accuracy      = lượt đúng / tổng lượt theo oracle

Mỗi tỷ lệ kèm khoảng tin cậy Wilson 95% vì mẫu nhỏ; không so trực tiếp với evaluator cũ.
"""
from collections import Counter, defaultdict
import math
import statistics


def wilson_interval(successes: int, total: int, z: float = 1.96) -> list[float] | None:
    """Khoảng tin cậy Wilson 95% cho tỷ lệ; None khi mẫu rỗng."""
    if total == 0:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [round(max(0.0, centre - margin), 3), round(min(1.0, centre + margin), 3)]


def rate(successes: int, total: int) -> dict:
    return {"value": round(successes / total, 3) if total else None, "n": total,
            "successes": successes, "ci95": wilson_interval(successes, total)}


def paired_turns(records: list[dict], oracle) -> list[tuple[dict, dict | None, dict]]:
    """Ghép (đáp án chuẩn, lượt thực tế hoặc None nếu không chạy tới, record) theo vị trí."""
    pairs = []
    for record in records:
        turns = record.get("turns", [])
        for index, gold in enumerate(oracle(record)):
            pairs.append((gold, turns[index] if index < len(turns) else None, record))
    return pairs


def quality_metrics(records: list[dict], oracle) -> list[dict]:
    """Một bản chỉ số cho mỗi mode (workflow/baseline), kèm phân rã theo nhóm câu hỏi."""
    by_mode = defaultdict(list)
    for record in records:
        by_mode[record["mode"]].append(record)
    report = []
    for mode, items in sorted(by_mode.items()):
        pairs = paired_turns(items, oracle)
        answerable = [(gold, turn) for gold, turn, _ in pairs if gold["status"] == "answerable"]
        others = [(gold, turn) for gold, turn, _ in pairs if gold["status"] != "answerable"]
        answered = [turn for _, turn in answerable
                    if turn and turn["status"] == "succeeded" and turn["score"]["execution_status"] == "succeeded"]
        correct_answers = sum(bool(turn["score"]["answer_correct"]) for turn in answered)
        clarified = sum(bool(turn) and turn["status"] == "needs_input" for _, turn in answerable)
        failed = sum(bool(turn) and turn["status"] == "failed" for _, turn in answerable)
        executed_wrongly = sum(bool(turn) and turn["score"]["execution_status"] != "not_attempted" for _, turn in others)
        classified = sum(bool(turn) and bool(turn["score"]["correct"]) for _, turn in others)
        turn_correct = sum(bool(turn) and bool(turn["score"]["correct"]) for _, turn, _ in pairs)

        groups = {}
        for group in sorted({record["group"] for record in items}):
            group_pairs = [(gold, turn) for gold, turn, record in pairs if record["group"] == group]
            groups[group] = rate(sum(bool(turn) and bool(turn["score"]["correct"]) for _, turn in group_pairs), len(group_pairs))
        by_status = {}
        for status in sorted({gold["status"] for gold, _ in others}):
            status_pairs = [(gold, turn) for gold, turn in others if gold["status"] == status]
            by_status[status] = rate(sum(bool(turn) and bool(turn["score"]["correct"]) for _, turn in status_pairs), len(status_pairs))

        seconds = sorted(turn["seconds"] for _, turn, _ in pairs if turn and turn.get("seconds") is not None)
        calls = [turn.get("llm_calls") or 0 for _, turn, _ in pairs if turn]
        failures = Counter(turn["score"]["failure_kind"] for _, turn, _ in pairs if turn and turn["score"]["failure_kind"])
        report.append({
            "mode": mode, "cases": len(items), "expected_turns": len(pairs),
            "missing_turns": sum(turn is None for _, turn, _ in pairs),
            "coverage": rate(len(answered), len(answerable)),
            "precision": rate(correct_answers, len(answered)),
            "answer_accuracy": rate(correct_answers, len(answerable)),
            "over_clarification": rate(clarified, len(answerable)),
            "answerable_failed": rate(failed, len(answerable)),
            "non_answerable_accuracy": rate(classified, len(others)),
            "non_answerable_by_status": by_status,
            "false_execution": rate(executed_wrongly, len(others)),
            "turn_accuracy": rate(turn_correct, len(pairs)),
            "by_group": groups,
            "failure_kinds": dict(failures),
            "latency_seconds": ({"p50": round(statistics.median(seconds), 3),
                                 "p95": seconds[math.ceil(len(seconds) * .95) - 1]} if seconds else None),
            "llm_calls_per_turn": round(sum(calls) / len(calls), 2) if calls else None,
        })
    return report


def format_metrics(report: list[dict]) -> str:
    """Bảng chữ ngắn để in cuối benchmark; số đầy đủ nằm trong metrics.json."""
    def show(item):
        if item["value"] is None:
            return "n/a"
        low, high = item["ci95"]
        return f"{item['value']*100:5.1f}% ({item['successes']}/{item['n']}, CI95 {low*100:.0f}–{high*100:.0f}%)"
    lines = []
    for item in report:
        lines.append(f"[{item['mode']}] {item['cases']} case, {item['expected_turns']} lượt")
        for key, label in (("turn_accuracy", "Đúng toàn bộ lượt"), ("coverage", "Độ phủ"), ("precision", "Độ chính xác khi trả lời"),
                           ("answer_accuracy", "Trả lời đúng/câu trả lời được"), ("over_clarification", "Hỏi lại thừa"),
                           ("non_answerable_accuracy", "Xử lý đúng câu không trả lời bằng dữ liệu"),
                           ("false_execution", "Chạy truy vấn sai chỗ")):
            lines.append(f"  {label:<44} {show(item[key])}")
        for group, value in item["by_group"].items():
            lines.append(f"    nhóm {group:<38} {show(value)}")
    return "\n".join(lines)
