import pytest
from pydantic import ValidationError

from app.schemas.visual import VisualMotif
from app.services.motif_service import MotifService, fallback_motif
from app.services.visual_service import infer_motif_kind


def motif(kind: str, nodes: list[dict], **extra) -> VisualMotif:
    return VisualMotif.model_validate({
        "kind": kind,
        "title": kind.replace("_", " "),
        "nodes": nodes,
        "edges": [],
        **extra,
    })


@pytest.mark.parametrize(("kind", "nodes", "assertion"), [
    ("agent_flow", [{"id": "agent", "label": "Agent", "role": "agent"}, {"id": "result", "label": "Result", "role": "result"}], lambda positions: positions["agent"][0] < positions["result"][0]),
    ("context_boundary", [{"id": "context", "label": "Context", "role": "context"}, {"id": "outside", "label": "Outside", "role": "outside"}], lambda positions: positions["context"][0] < positions["outside"][0]),
    ("verification_loop", [{"id": "agent", "label": "Run", "role": "agent"}, {"id": "verify", "label": "Verify", "role": "verify"}], lambda positions: positions["agent"] != positions["verify"]),
    ("tool_stack", [{"id": "one", "label": "Tool one", "role": "tool"}, {"id": "two", "label": "Tool two", "role": "tool"}], lambda positions: positions["one"][1] < positions["two"][1]),
    ("before_after", [{"id": "before", "label": "Chaos", "role": "before"}, {"id": "after", "label": "Control", "role": "after"}], lambda positions: positions["before"][0] < positions["after"][0]),
])
def test_each_motif_kind_has_a_distinct_deterministic_layout(kind, nodes, assertion) -> None:
    positions = MotifService(None)._positions(motif(kind, nodes))
    assert assertion(positions)


def test_before_after_requires_both_panels() -> None:
    with pytest.raises(ValidationError, match="before and after"):
        motif("before_after", [{"id": "before", "label": "Chaos", "role": "before"}, {"id": "other", "label": "More chaos", "role": "before"}])


def test_verification_loop_requires_a_check() -> None:
    with pytest.raises(ValidationError, match="verification node"):
        motif("verification_loop", [{"id": "start", "label": "Start", "role": "agent"}, {"id": "result", "label": "Result", "role": "result"}])


@pytest.mark.parametrize("kind", ["agent_flow", "context_boundary", "verification_loop", "tool_stack", "before_after"])
def test_type_specific_fallbacks_always_preserve_the_requested_kind(kind: str) -> None:
    generated = fallback_motif(kind, "Show chaotic work on the left and controlled work on the right", "Keep control")
    assert generated.kind == kind


@pytest.mark.parametrize(("prompt", "expected"), [
    ("Show a chaotic workflow on the left side and a controlled workflow on the right side.", "before_after"),
    ("Show what is inside the context boundary and what remains outside.", "context_boundary"),
    ("Show the verification loop and retry path.", "verification_loop"),
    ("Show a layered tool stack.", "tool_stack"),
    ("Show an agent using tools to produce a result.", "agent_flow"),
])
def test_auto_infers_clear_visual_grammar(prompt: str, expected: str) -> None:
    assert infer_motif_kind(prompt) == expected
