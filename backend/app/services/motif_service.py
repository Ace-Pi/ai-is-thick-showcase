import json
import math
import re
import textwrap
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.config import AppConfig
from app.schemas.visual import VisualMotif


CANVAS = (960, 206)
ROLE_RANK = {"context": 0, "before": 0, "agent": 1, "mcp": 2, "tool": 2, "neutral": 2, "verify": 3, "result": 3, "after": 3}

class MotifService:
    """Render a validated visual motif through Remotion, with a local fallback."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def render(self, motif: VisualMotif, output_path: Path | None = None) -> Image.Image:
        if self.config.remotion_enabled:
            rendered = self._render_remotion(motif, output_path)
            if rendered is not None:
                return rendered
        return self._render_fallback(motif)

    def _render_remotion(
        self, motif: VisualMotif, output_path: Path | None
    ) -> Image.Image | None:
        project = self.config.remotion_project_path
        executable = project / "node_modules" / ".bin" / "remotion"
        npm = shutil.which("npm")
        if not project.is_dir() or not executable.is_file() or npm is None:
            return None
        with tempfile.TemporaryDirectory(prefix="ait-motif-") as directory:
            directory_path = Path(directory)
            props_path = directory_path / "motif.json"
            render_path = output_path or directory_path / "motif.png"
            render_path.parent.mkdir(parents=True, exist_ok=True)
            props_path.write_text(json.dumps({"motif": motif.model_dump(mode="json")}))
            command = [
                npm,
                "--prefix",
                str(project),
                "run",
                "render:still",
                "--",
                str(render_path),
                f"--props={props_path}",
            ]
            try:
                completed = subprocess.run(
                    command,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=45,
                )
            except (OSError, subprocess.SubprocessError):
                return None
            if completed.returncode != 0 or not render_path.is_file():
                return None
            try:
                with Image.open(render_path) as rendered:
                    return rendered.convert("RGBA")
            except (OSError, ValueError):
                return None

    def _render_fallback(self, motif: VisualMotif) -> Image.Image:
        image = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        width, height = CANVAS
        positions = self._positions(motif)
        nodes_by_id = {node.id: node for node in motif.nodes}
        self._draw_layout_decoration(draw, motif)
        for index, edge in enumerate(motif.edges):
            source = positions.get(edge.source)
            target = positions.get(edge.target)
            if source is None or target is None:
                continue
            if math.hypot(target[0] - source[0], target[1] - source[1]) < 130 and not edge.label:
                continue
            x1, y1, x2, y2 = _edge_endpoints(source, target)
            chaotic = motif.kind == "before_after" and nodes_by_id[edge.source].role == "before"
            if chaotic:
                _draw_dashed_line(draw, x1, y1, x2, y2, fill="#ff2d8d", width=5)
            else:
                draw.line((x1, y1, x2, y2), fill="#70b0ff", width=5)
            angle = math.atan2(y2 - y1, x2 - x1)
            arrow = 18
            points = [(x2, y2), (x2 - arrow * math.cos(angle - 0.55), y2 - arrow * math.sin(angle - 0.55)), (x2 - arrow * math.cos(angle + 0.55), y2 - arrow * math.sin(angle + 0.55))]
            draw.polygon(points, fill="#ff2d8d" if chaotic else "#61e2d2")
            if edge.label:
                badge_x, badge_y = round((x1 + x2) / 2), round((y1 + y2) / 2)
                label_font = _font(12, bold=True)
                lines = textwrap.wrap(edge.label, width=18)[:2] or [edge.label]
                label_text = "\n".join(lines)
                bbox = draw.multiline_textbbox((0, 0), label_text, font=label_font, spacing=2)
                label_width, label_height = min(160, max(96, bbox[2] - bbox[0] + 18)), bbox[3] - bbox[1] + 12
                label_top = min(y1, y2) - label_height - 41
                draw.rounded_rectangle((badge_x - label_width // 2, label_top, badge_x + label_width // 2, label_top + label_height), radius=10, fill="#0d0d0f", outline="#70b0ff", width=2)
                draw.multiline_text((badge_x - (bbox[2] - bbox[0]) // 2, label_top + 5), label_text, fill="#f3eadb", font=label_font, spacing=2)
        for node in self._ordered_nodes(motif):
            x, y = positions[node.id]
            compact = motif.kind != "agent_flow"
            node_font = _font(22 if compact else 21, bold=True)
            lines = textwrap.wrap(node.label, width=15) or [node.label]
            line_heights = [draw.textbbox((0, 0), line, font=node_font)[3] for line in lines]
            box_width = min(194 if not compact else 210, max(158 if not compact else 174, max(draw.textbbox((0, 0), line, font=node_font)[2] for line in lines) + (24 if compact else 36)))
            box_height = max(46 if compact else 62, (15 if compact else 24) + sum(line_heights) + 4 * (len(lines) - 1))
            left, top = x - box_width // 2, y - box_height // 2
            right, bottom = x + box_width // 2, y + box_height // 2
            accent = node.id == motif.accent_node or node.role in {"mcp", "tool"}
            amber_accent = accent and node.role not in {"before", "after", "result", "verify"}
            color = "#ff2d8d" if node.role == "before" else "#61e2d2" if node.role in {"after", "result", "verify"} else "#ffb347" if amber_accent else "#f3eadb"
            text_color = "#ffe2a7" if amber_accent else color
            draw.rounded_rectangle((left, top, right, bottom), radius=18, fill=(13, 13, 15, 225), outline=color, width=3)
            current_y = top + 12
            for line in lines:
                bbox = draw.textbbox((0, 0), line, font=node_font)
                draw.text((x - (bbox[2] - bbox[0]) // 2, current_y), line, fill=text_color, font=node_font)
                current_y += bbox[3] - bbox[1] + 4
        return image

    def _draw_layout_decoration(self, draw: ImageDraw.ImageDraw, motif: VisualMotif) -> None:
        width, height = CANVAS
        if motif.kind == "before_after":
            draw.rounded_rectangle((round(width * .02), round(height * .15), round(width * .48), round(height * .93)), radius=18, outline="#ff2d8d", width=2, fill=(255, 45, 141, 12))
            draw.rounded_rectangle((round(width * .52), round(height * .15), round(width * .98), round(height * .93)), radius=18, outline="#61e2d2", width=2, fill=(97, 226, 210, 12))
            draw.text((round(width * .25) - 30, 2), motif.before_label or "BEFORE", fill="#ff2d8d", font=_font(12, bold=True))
            draw.text((round(width * .75) - 25, 2), motif.after_label or "AFTER", fill="#61e2d2", font=_font(12, bold=True))
        elif motif.kind == "context_boundary":
            draw.rounded_rectangle((round(width * .04), round(height * .09), round(width * .62), round(height * .91)), radius=24, outline="#70b0ff", width=2, fill=(112, 176, 255, 12))
            draw.text((round(width * .06), 12), motif.boundary_label or "BOUNDARY", fill="#70b0ff", font=_font(12, bold=True))
        elif motif.kind == "verification_loop":
            draw.ellipse((round(width * .20), round(height * .04), round(width * .80), round(height * .96)), outline="#61e2d2", width=2)
        elif motif.kind == "tool_stack":
            draw.rounded_rectangle((round(width * .31), round(height * .04), round(width * .69), round(height * .96)), radius=18, outline="#ff2d8d", width=2, fill=(255, 45, 141, 10))

    def _ordered_nodes(self, motif: VisualMotif):
        if motif.kind != "agent_flow":
            return motif.nodes
        return [item[1] for item in sorted(enumerate(motif.nodes), key=lambda item: (ROLE_RANK.get(item[1].role, 2), item[0]))]

    def _positions(self, motif: VisualMotif) -> dict[str, tuple[int, int]]:
        width, height = CANVAS
        nodes = self._ordered_nodes(motif)
        if motif.kind == "agent_flow":
            has_context = any(node.role in {"context", "before"} for node in nodes)
            start, end = ((0.11, 0.89) if has_context else (0.19, 0.81))
            step = (end - start) / max(1, len(nodes) - 1)
            return {node.id: (round((start + step * index) * width), round(0.50 * height)) for index, node in enumerate(nodes)}
        if motif.kind == "before_after":
            positions: dict[str, tuple[int, int]] = {}
            for role, x in (("before", .27), ("after", .73)):
                panel = [node for node in nodes if node.role == role]
                for index, node in enumerate(panel):
                    wobble = -.045 if role == "before" and index % 2 == 0 else .035 if role == "before" else 0
                    step = .34 if len(panel) == 2 else .23
                    positions[node.id] = (round((x + wobble) * width), round((.5 + (index - (len(panel) - 1) / 2) * step) * height))
            return positions
        if motif.kind == "verification_loop":
            return {node.id: (round((.5 + math.cos(-math.pi / 2 + 2 * math.pi * index / len(nodes)) * .29) * width), round((.52 + math.sin(-math.pi / 2 + 2 * math.pi * index / len(nodes)) * .31) * height)) for index, node in enumerate(nodes)}
        if motif.kind == "tool_stack":
            return {node.id: (round(.5 * width), round((.16 + .68 * index / max(1, len(nodes) - 1)) * height)) for index, node in enumerate(nodes)}
        if motif.kind == "context_boundary":
            inside = [node for node in nodes if node.role != "outside"]
            outside = [node for node in nodes if node not in inside]
            positions = {node.id: (round(.39 * width), round((.3 + .42 * index / max(1, len(inside) - 1)) * height)) for index, node in enumerate(inside)}
            positions.update({node.id: (round(.83 * width), round((.42 + index * .2) * height)) for index, node in enumerate(outside)})
            return positions
        return {node.id: (round((.14 + index * .2) * width), round(.56 * height)) for index, node in enumerate(nodes)}


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if path.is_file():
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _edge_endpoints(
    source: tuple[int, int], target: tuple[int, int]
) -> tuple[int, int, int, int]:
    """Anchor connectors at the perimeter of motif nodes, not their centres."""
    source_x, source_y = source
    target_x, target_y = target
    distance = max(1.0, math.hypot(target_x - source_x, target_y - source_y))
    # The fallback nodes have a 158px minimum width. Keeping a small inset
    # means arrow heads meet the border without protruding through the label.
    inset = min(79.0, max(0.0, distance / 2 - 8.0))
    offset_x = (target_x - source_x) / distance * inset
    offset_y = (target_y - source_y) / distance * inset
    return (
        round(source_x + offset_x),
        round(source_y + offset_y),
        round(target_x - offset_x),
        round(target_y - offset_y),
    )


def _draw_dashed_line(draw: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int, *, fill: str, width: int) -> None:
    """Draw a broken handoff for intentionally chaotic comparison states."""
    distance = max(1.0, math.hypot(x2 - x1, y2 - y1))
    dash, gap = 12, 8
    unit_x, unit_y = (x2 - x1) / distance, (y2 - y1) / distance
    cursor = 0.0
    while cursor < distance:
        end = min(distance, cursor + dash)
        draw.line((x1 + unit_x * cursor, y1 + unit_y * cursor, x1 + unit_x * end, y1 + unit_y * end), fill=fill, width=width)
        cursor += dash + gap


def default_motif(metaphor: str, headline: str) -> VisualMotif:
    return VisualMotif.model_validate({
        "kind": "agent_flow",
        "title": "LLM / TOOLKIT / RESULT",
        "caption": " ".join((metaphor or headline).split())[:170],
        "nodes": [
            {"id": "llm", "label": "LLM", "role": "agent"},
            {"id": "tools", "label": "Tools", "role": "tool"},
            {"id": "result", "label": "Quality result", "role": "result"},
        ],
        "edges": [
            {"source": "llm", "target": "tools"},
            {"source": "tools", "target": "result"},
        ],
        "accent_node": "tools",
    })


def _comparison_sections(prompt: str) -> tuple[str, str] | None:
    """Read explicitly described left/right panels from a short direction."""
    direction = " ".join(prompt.split())
    left = re.search(
        r"\b(?:on\s+)?(?:the\s+)?left(?:\s+side)?\s+(?:shows?|showing|contains?|including|includes?|depicts?|has|is)\s+|"
        r"\b(?:on\s+)?(?:the\s+)?left(?:\s+side)?\s*:\s*",
        direction,
        re.IGNORECASE,
    )
    right = re.search(
        r"\b(?:on\s+)?(?:the\s+)?right(?:\s+side)?\s+(?:shows?|showing|contains?|including|includes?|depicts?|has|is)\s+|"
        r"\b(?:on\s+)?(?:the\s+)?right(?:\s+side)?\s*:\s*",
        direction,
        re.IGNORECASE,
    )
    if left and right and left.end() <= right.start():
        before = direction[left.end():right.start()]
        after = direction[right.end():]
        before = re.sub(r"\s+and(?:\s+the)?\s*$", "", before, flags=re.IGNORECASE).strip(" ,;:-.")
        after = after.strip(" ,;:-.")
        if before and after:
            return before, after

    before = re.search(r"\bbefore\s*(?:shows?|showing|contains?|is|:|-)\s*", direction, re.IGNORECASE)
    after = re.search(r"\bafter\s*(?:shows?|showing|contains?|is|:|-)\s*", direction, re.IGNORECASE)
    if before and after and before.end() <= after.start():
        before_text = direction[before.end():after.start()].strip(" ,;:-.")
        after_text = direction[after.end():].strip(" ,;:-.")
        if before_text and after_text:
            return before_text, after_text
    return None


def _panel_heading_and_nodes(text: str) -> tuple[str | None, list[str]]:
    """Extract a concise panel heading and its described items."""
    text = " ".join(text.split()).strip(" ,;:-.")
    without_article = re.sub(r"^(?:a|an|the)\s+", "", text, flags=re.IGNORECASE)
    heading_match = re.match(
        r"^(.{1,52}?\b(?:workflow|process|approach|setup|system|task|result|output|flow|state)\b)",
        without_article,
        re.IGNORECASE,
    )
    heading = heading_match.group(1).strip(" ,;:-.") if heading_match else None
    remainder = without_article[heading_match.end():] if heading_match else text
    remainder = re.sub(r"^(?:and|with|including|such as|where|that|which)\b\s*", "", remainder, flags=re.IGNORECASE)
    remainder = re.sub(r"\b(?:leads?\s+to|results?\s+in|causes?|followed\s+by|then)\b", "|", remainder, flags=re.IGNORECASE)
    remainder = re.sub(r"\s+and\s+", "|", remainder, flags=re.IGNORECASE)
    labels = [re.sub(r"\s+", " ", item).strip(" ,;:-.")[:64] for item in re.split(r"[|,;]", remainder)]
    return heading, [label for label in labels if label]


def _comparison_motif(prompt: str, headline: str) -> VisualMotif | None:
    sections = _comparison_sections(prompt)
    if sections is None:
        return None
    before_text, after_text = sections
    before_heading, before_labels = _panel_heading_and_nodes(before_text)
    after_heading, after_labels = _panel_heading_and_nodes(after_text)

    # Keep the familiar labels for very short directions, while using explicit
    # panel descriptions whenever the user supplies them.
    before_label = before_heading.upper() if before_heading else (
        "CHAOTIC WORKFLOW" if "chaos" in prompt.casefold() or "chaotic" in prompt.casefold() else "BEFORE"
    )
    after_label = after_heading.upper() if after_heading else (
        "CONTROLLED WORKFLOW" if "control" in prompt.casefold() else "AFTER"
    )
    before_labels = before_labels or [before_text[:64]]
    after_labels = after_labels or [after_text[:64]]

    nodes = []
    edges = []
    for role, labels in (("before", before_labels[:4]), ("after", after_labels[:4])):
        previous_id = None
        for index, label in enumerate(labels):
            slug = re.sub(r"[^a-z0-9]+", "-", label.casefold()).strip("-")[:24].rstrip("-") or "item"
            node_id = f"{role}-{index + 1}-{slug}"
            nodes.append({"id": node_id, "label": label, "role": role})
            if previous_id:
                edges.append({"source": previous_id, "target": node_id})
            previous_id = node_id

    return VisualMotif.model_validate({
        "kind": "before_after",
        "title": headline[:80],
        "before_label": before_label[:48],
        "after_label": after_label[:48],
        "nodes": nodes,
        "edges": edges,
        "accent_node": nodes[-1]["id"],
    })


def fallback_motif(kind: str, prompt: str, headline: str) -> VisualMotif:
    """Return a readable type-specific still when a provider ignores its schema.

    This is deliberately content-light: it preserves the user's requested
    visual grammar instead of silently substituting a generic agent flow.
    """
    direction = prompt.casefold()
    if kind == "before_after":
        comparison = _comparison_motif(prompt, headline)
        if comparison is not None:
            return comparison
        before_label = "CHAOTIC WORKFLOW" if "chaos" in direction or "chaotic" in direction else "BEFORE"
        after_label = "CONTROLLED WORKFLOW" if "control" in direction else "AFTER"
        return VisualMotif.model_validate({
            "kind": kind, "title": headline[:80], "before_label": before_label, "after_label": after_label,
            "nodes": [
                {"id": "unclear-task", "label": "Unclear task", "role": "before"},
                {"id": "rework", "label": "Rework", "role": "before"},
                {"id": "bounded-task", "label": "Bounded task", "role": "after"},
                {"id": "checks", "label": "Tools + checks", "role": "after"},
            ],
            "edges": [{"source": "unclear-task", "target": "rework"}, {"source": "bounded-task", "target": "checks"}],
            "accent_node": "checks",
        })
    if kind == "context_boundary":
        return VisualMotif.model_validate({
            "kind": kind, "title": headline[:80], "boundary_label": "WORKING CONTEXT",
            "nodes": [{"id": "task", "label": "Bounded task", "role": "context"}, {"id": "tools", "label": "Allowed tools", "role": "inside"}, {"id": "noise", "label": "Everything else", "role": "outside"}],
            "edges": [{"source": "task", "target": "tools"}], "accent_node": "tools",
        })
    if kind == "verification_loop":
        return VisualMotif.model_validate({
            "kind": kind, "title": headline[:80],
            "nodes": [{"id": "task", "label": "Run task", "role": "agent"}, {"id": "check", "label": "Verify", "role": "verify"}, {"id": "improve", "label": "Improve", "role": "tool"}],
            "edges": [{"source": "task", "target": "check"}, {"source": "check", "target": "improve"}, {"source": "improve", "target": "task", "label": "retry"}], "accent_node": "check",
        })
    if kind == "tool_stack":
        return VisualMotif.model_validate({
            "kind": kind, "title": headline[:80],
            "nodes": [{"id": "context", "label": "Context", "role": "layer"}, {"id": "tools", "label": "Tools", "role": "tool"}, {"id": "checks", "label": "Checks", "role": "layer"}],
            "edges": [{"source": "context", "target": "tools"}, {"source": "tools", "target": "checks"}], "accent_node": "tools",
        })
    return default_motif(prompt, headline)


def normalize_motif(motif: VisualMotif) -> VisualMotif:
    """Return a validated motif without replacing its generated visual story.

    The renderer determines placement from a node's role, which keeps an
    ``agent_flow`` readable left-to-right without requiring every prompt to
    collapse into the same LLM → Tools → Quality result diagram.
    """
    return motif
