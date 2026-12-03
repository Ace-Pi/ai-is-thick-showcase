import math
import re
from pathlib import Path
from textwrap import wrap

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

from app.config import AppConfig
from app.models.visual import Asset, PosterTemplate, VisualConcept
from app.schemas.visual import PosterSize, RobotAssetMetadata, RobotComposition, VisualMotif
from app.services.motif_service import MotifService, default_motif, normalize_motif


SIZE_MAP: dict[str, tuple[int, int]] = {
    "1080x1350": (1080, 1350),
    "1080x1080": (1080, 1080),
}
Bounds = tuple[int, int, int, int]


class PosterService:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.motif_service = MotifService(config)

    def dimensions(self, size: PosterSize) -> tuple[int, int]:
        return SIZE_MAP[size]

    def render(
        self,
        *,
        concept: VisualConcept,
        template: PosterTemplate,
        asset: Asset,
        size: PosterSize,
        output_path: Path,
        secondary_asset: Asset | None = None,
    ) -> Path:
        width, height = self.dimensions(size)
        config = template.template_config_json or {}
        background = _color(config.get("background"), "#0d0d0f")
        accent = _color(config.get("accent"), "#ff2d8d")
        cream = "#f3eadb"
        blue = "#57d9ff"
        image = Image.new("RGB", (width, height), background)
        draw = ImageDraw.Draw(image)
        self._texture(draw, width, height)
        layout = template.layout_type
        if (concept.motif_json or {}).get("kind") == "creative_image":
            self._editorial_image(draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue)
        elif layout == "big_lesson":
            self._big_lesson(draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue)
        elif layout == "split_statement":
            self._split_statement(draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue)
        else:
            self._statement(draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue)
        self._wordmark(image, width, height)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(output_path, format="PNG", optimize=False, compress_level=9)
        return output_path

    def _texture(self, draw: ImageDraw.ImageDraw, width: int, height: int) -> None:
        for x in range(0, width, 54):
            draw.line((x, 0, x, height), fill="#17171b", width=1)
        for y in range(0, height, 54):
            draw.line((0, y, width, y), fill="#121216", width=1)
        draw.ellipse((width - 310, -120, width + 100, 290), outline="#24242a", width=8)
        draw.ellipse((-200, height - 290, 170, height + 100), outline="#1b1b22", width=5)

    def render_carousel_slide(self, *, content, asset, template, position: int, count: int, output_path: Path, secondary_asset=None) -> Path:
        """Carousel layout within the existing deterministic composition engine."""
        image = Image.new("RGB", (1080, 1350), _color(template.template_config_json.get("background"), "#0d0d0f"))
        draw = ImageDraw.Draw(image)
        self._texture(draw, 1080, 1350)
        accent = _color(template.template_config_json.get("accent"), "#ff2d8d")
        draw.text((80, 65), "AI IS THICK", font=_font(28, bold=True), fill=accent)
        draw.text((865, 65), f"{position:02d} / {count:02d}", font=_font(28, bold=True), fill="#f3eadb")
        draw.rectangle((80, 120, 1000, 126), fill=accent)
        if content.motif and content.motif.kind in {"creative_image", "creative_svg"}:
            return self._render_carousel_editorial_motif(
                image=image,
                draw=draw,
                content=content,
                asset=asset,
                secondary_asset=secondary_asset,
                template=template,
                output_path=output_path,
                position=position,
                count=count,
                headline_box=(90, 138, 990, 317),
                accent=accent,
            )
        headline_box = (80, 175, 1000, 420)
        headline_bottom = self._carousel_text(draw, content.headline.upper(), headline_box, 72, 38, "#f3eadb", bold=True)
        has_diagram = content.visual_type == "diagram"
        has_process = content.visual_type == "process"
        body_top = max(340, headline_bottom + 30)
        annotation_box = self._carousel_annotation_box(content.annotation_layout, (110, body_top, 610, body_top + 100))
        annotation_bottom = body_top
        process_box = None
        if has_process:
            annotation_bottom = self._carousel_annotation(draw, content.annotation, annotation_box, accent, self._carousel_annotation_font_size(content.annotation_layout))
            process_top = max(
                body_top + 24,
                annotation_bottom + 28 if content.annotation and content.annotation_layout is None else body_top + 24,
            )
            process_box = (100, process_top, 650, 930)
            body_bottom = self._draw_process(draw, content.body, process_box, accent)
            body_box = (process_box[0], process_box[1], process_box[2], max(process_box[1] + 32, body_bottom))
        else:
            body_bottom_limit = 650 if has_diagram else 900 if content.visual_type == "comparison" else 700
            body_box = (100, body_top, 980, body_bottom_limit)
            body_layer = Image.new("RGBA", (1080, 1350), (0, 0, 0, 0))
            body_draw = ImageDraw.Draw(body_layer)
            if content.visual_type == "comparison" and content.body:
                paragraphs=content.body.split("\n",1)
                if len(paragraphs)==1:
                    words=content.body.split(); mid=max(1,len(words)//2)
                    paragraphs=[" ".join(words[:mid])," ".join(words[mid:])]
                body_bottom = max(
                    self._carousel_text(body_draw, paragraphs[0], (100,body_top,500,900), 36, 28, "#f3eadb"),
                    self._carousel_text(body_draw, paragraphs[1], (580,body_top,980,900), 36, 28, "#f3eadb"),
                )
            else:
                body_bottom = self._carousel_text(body_draw, content.body, body_box, 40, 28, "#f3eadb")

            frame_bottom = body_bottom + 20
            if content.visual_type == "comparison":
                draw.rectangle((70, body_top - 20, 1010, frame_bottom), outline=accent, width=3)
                draw.line((540,body_top-20,540,frame_bottom),fill=accent,width=3)
            elif content.visual_type == "takeaway":
                draw.rectangle((70, body_top - 20, 82, frame_bottom), fill=accent)
            elif content.visual_type == "evidence":
                draw.rectangle((70, body_top - 20, 1010, frame_bottom), fill="#1b1b22")
            image.paste(body_layer, (0, 0), body_layer)
            draw = ImageDraw.Draw(image)

        geometry = {
            "headline": headline_box,
            "subheadline": body_box,
            "motif": (80, body_bottom + 35, 1000, body_bottom + 235),
            "robot-default": (690, 740, 1000, 1080),
            "progress-indicator": (450, 1280, 1000, 1287),
            "wordmark-safe-area": (0, int(1350 * 0.76), int(1080 * 0.40), 1350),
            "footer": (80, 1260, 1000, 1300),
        }
        if has_process:
            motif_box = process_box
            robot_top = min(max(660, process_box[1] + 60), 900)
        elif has_diagram:
            annotation_top = body_bottom + 24
            annotation_box = self._carousel_annotation_box(content.annotation_layout, (110, annotation_top, 610, annotation_top + 100))
            annotation_bottom = self._carousel_annotation(draw, content.annotation, annotation_box, accent, self._carousel_annotation_font_size(content.annotation_layout))
            annotation_flow_bottom = annotation_bottom if content.annotation and content.annotation_layout is None else body_bottom
            motif_top = max(700, (annotation_flow_bottom + 28) if content.annotation else body_bottom + 40)
            motif_box = (80, motif_top, 1000, min(motif_top + 210, 970))
            robot_top = min(motif_box[3] + 26, 1030)
        elif content.visual_type == "comparison":
            annotation_top = body_bottom + 44
            annotation_box = self._carousel_annotation_box(content.annotation_layout, (500, annotation_top, 1000, annotation_top + 100))
            annotation_bottom = self._carousel_annotation(draw, content.annotation, annotation_box, accent, self._carousel_annotation_font_size(content.annotation_layout))
            annotation_flow_bottom = annotation_bottom if content.annotation and content.annotation_layout is None else body_bottom
            motif_top = (annotation_flow_bottom + 35) if content.annotation else body_bottom + 35
            motif_box = (80, motif_top, 1000, motif_top + 200)
            robot_top = min(max(660, annotation_flow_bottom + 24), 1060) if content.annotation else 1030
        else:
            annotation_gap = 44 if content.visual_type in {"takeaway", "evidence"} else 24
            annotation_top = body_bottom + annotation_gap
            annotation_box = self._carousel_annotation_box(content.annotation_layout, (110, annotation_top, 610, annotation_top + 100))
            annotation_bottom = self._carousel_annotation(draw, content.annotation, annotation_box, accent, self._carousel_annotation_font_size(content.annotation_layout))
            annotation_flow_bottom = annotation_bottom if content.annotation and content.annotation_layout is None else body_bottom
            motif_top = (annotation_flow_bottom + 35) if content.annotation else body_bottom + 35
            motif_box = (80, motif_top, 1000, motif_top + 200)
            robot_top = min(max(660, (annotation_flow_bottom + 24) if content.annotation else body_bottom + 60), 810)
        geometry["annotation"] = (
            annotation_box[0],
            annotation_box[1],
            annotation_box[2],
            max(annotation_box[1] + 32, annotation_bottom + 10),
        )
        geometry["motif"] = motif_box
        geometry["robot-default"] = (690, robot_top, 1000, min(robot_top + 245, 1260))

        concept = VisualConcept(
            metaphor=content.headline,
            headline=content.headline,
            motif_json=content.motif.model_dump() if content.motif else None,
            robot_composition_json=content.robot_composition.model_dump(),
            secondary_robot_composition_json=content.secondary_robot_composition.model_dump() if content.secondary_robot_composition else None,
        )
        if has_diagram:
            self._place_motif(image, concept, motif_box, geometry)
        self._render_robots(draw, image, concept, asset, secondary_asset, template, geometry, 1080, 1350, accent, "#57d9ff")
        self._wordmark(image, 1080, 1350)
        draw = ImageDraw.Draw(image)
        progress_start, progress_end = 450, 1000
        progress_width = progress_end - progress_start
        draw.rectangle((progress_start,1280,progress_end,1287), fill="#303039")
        draw.rectangle((progress_start,1280,progress_start+round(progress_width*position/count),1287), fill=accent)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(output_path, format="PNG", compress_level=9)
        return output_path

    def _render_carousel_editorial_motif(
        self, *, image, draw, content, asset, secondary_asset, template, output_path,
        position, count, headline_box, accent,
    ):
        """Use poster-sized art while preserving the slide's selected layout treatment."""
        self._carousel_text(draw, content.headline.upper(), headline_box, 72, 34, "#f3eadb", bold=True)
        margin = 90
        image_top = round(1350 * 0.25)
        image_height = round((1080 - 2 * margin) * 512 / 1152)
        motif_box = (margin, image_top, 1080 - margin, image_top + image_height)
        self._place_motif(
            image,
            VisualConcept(
                metaphor=content.headline,
                headline=content.headline,
                motif_json=content.motif.model_dump(),
                robot_composition_json=content.robot_composition.model_dump(),
                secondary_robot_composition_json=content.secondary_robot_composition.model_dump() if content.secondary_robot_composition else None,
            ),
            motif_box,
            {"motif": motif_box},
        )
        if content.visual_type == "diagram":
            draw.rectangle(motif_box, outline=accent, width=3)

        body_top = motif_box[3] + 26
        annotation_top = body_top
        annotation_bottom = body_top
        process_box = None
        robot_default = (round(1080 * 0.58), round(1350 * 0.62), round(1080 * 0.92), round(1350 * 0.87))
        body_layer = Image.new("RGBA", (1080, 1350), (0, 0, 0, 0))
        body_draw = ImageDraw.Draw(body_layer)

        if content.visual_type == "process":
            annotation_box = self._carousel_annotation_box(
                content.annotation_layout,
                (margin, annotation_top, round(1080 * 0.53), annotation_top + 85),
            )
            annotation_bottom = self._carousel_annotation(
                draw, content.annotation, annotation_box, accent,
                self._carousel_annotation_font_size(content.annotation_layout),
            )
            process_top = max(
                body_top + 24,
                annotation_bottom + 28 if content.annotation and content.annotation_layout is None else body_top + 24,
            )
            process_box = (100, process_top, 650, 1190)
            body_bottom = self._draw_process(body_draw, content.body, process_box, accent)
            body_box = (process_box[0], process_box[1], process_box[2], max(process_box[1] + 32, body_bottom))
            robot_default = (690, process_top, 1000, 1190)
        elif content.visual_type == "comparison":
            paragraphs = content.body.split("\n", 1)
            if len(paragraphs) == 1:
                words = content.body.split()
                mid = max(1, len(words) // 2)
                paragraphs = [" ".join(words[:mid]), " ".join(words[mid:])]
            left_box = (margin + 18, body_top + 14, 505, body_top + 210)
            right_box = (575, body_top + 14, 1080 - margin - 18, body_top + 210)
            body_bottom = max(
                self._carousel_text(body_draw, paragraphs[0], left_box, 36, 24, "#f3eadb"),
                self._carousel_text(body_draw, paragraphs[1], right_box, 36, 24, "#f3eadb"),
            )
            body_box = (margin + 18, body_top, 1080 - margin - 18, body_bottom)
            frame_bottom = body_bottom + 14
            draw.rounded_rectangle((70, body_top, 1010, frame_bottom), radius=18, outline=accent, width=3)
            draw.line((540, body_top, 540, frame_bottom), fill=accent, width=3)
            annotation_top = body_bottom + 35
            robot_default = (700, round(1350 * 0.72), round(1080 * 0.92), round(1350 * 0.93))
            annotation_box = self._carousel_annotation_box(
                content.annotation_layout,
                (500, annotation_top, 1000, annotation_top + 85),
            )
            annotation_bottom = self._carousel_annotation(
                draw, content.annotation, annotation_box, accent,
                self._carousel_annotation_font_size(content.annotation_layout),
            )
        else:
            body_box = (margin + 10, body_top + 8, 1080 - margin - 10, body_top + 210)
            if content.visual_type == "evidence":
                draw.rounded_rectangle((70, body_top - 8, 1010, body_top + 220), radius=18, fill="#1b1b22", outline="#34343c", width=2)
            if content.visual_type == "takeaway":
                draw.rectangle((70, body_top - 8, 82, body_top + 220), fill=accent)
                body_box = (margin + 34, body_top + 8, 1080 - margin - 10, body_top + 210)
            text_size = 44 if content.visual_type == "takeaway" else 38 if content.visual_type == "evidence" else 40
            body_bottom = self._carousel_text(
                body_draw, content.body, body_box, text_size, 24,
                "#f3eadb", bold=content.visual_type == "takeaway",
            )
            annotation_gap = 44 if content.visual_type in {"takeaway", "evidence"} else 24
            annotation_top = body_bottom + annotation_gap
            annotation_box = self._carousel_annotation_box(
                content.annotation_layout,
                (margin, annotation_top, round(1080 * 0.53), annotation_top + 85),
            )
            annotation_bottom = self._carousel_annotation(
                draw, content.annotation, annotation_box, accent,
                self._carousel_annotation_font_size(content.annotation_layout),
            )

        image.paste(body_layer, (0, 0), body_layer)
        draw = ImageDraw.Draw(image)
        geometry = {
            "headline": headline_box,
            "subheadline": body_box,
            "motif": motif_box,
            "robot-default": robot_default,
            "progress-indicator": (450, 1280, 1000, 1287),
            "wordmark-safe-area": (0, int(1350 * 0.76), int(1080 * 0.40), 1350),
            "footer": (round(1080 * 0.48), round(1350 * 0.92), 1080 - margin, round(1350 * 0.98)),
        }
        geometry["annotation"] = (
            annotation_box[0], annotation_box[1], annotation_box[2],
            max(annotation_box[1] + 32, annotation_bottom + 10),
        )
        concept = VisualConcept(
            metaphor=content.headline,
            headline=content.headline,
            motif_json=content.motif.model_dump(),
            robot_composition_json=content.robot_composition.model_dump(),
            secondary_robot_composition_json=content.secondary_robot_composition.model_dump() if content.secondary_robot_composition else None,
        )
        self._render_robots(draw, image, concept, asset, secondary_asset, template, geometry, 1080, 1350, accent, "#57d9ff")
        self._wordmark(image, 1080, 1350)
        draw = ImageDraw.Draw(image)
        progress_start, progress_end = 450, 1000
        progress_width = progress_end - progress_start
        draw.rectangle((progress_start, 1280, progress_end, 1287), fill="#303039")
        draw.rectangle((progress_start, 1280, progress_start + round(progress_width * position / count), 1287), fill=accent)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(output_path, format="PNG", compress_level=9)
        return output_path

    def _carousel_text(self, draw, text, box, initial, minimum, color, bold=False):
        x,y,right,bottom=box
        if not text: return y
        for size in range(initial, minimum-1, -2):
            font=_font(size, bold=bold)
            lines="\n".join(_wrap_balanced(draw, text, font, right-x))
            bounds=draw.multiline_textbbox((x,y), lines, font=font, spacing=10)
            if bounds[2] <= right and bounds[3] <= bottom:
                draw.multiline_text((x,y), lines, font=font, fill=color, spacing=10)
                return bounds[3]
        raise ValueError("Slide text exceeds its safe area; shorten the copy or select a detail layout")

    def _process_steps(self, text: str) -> list[str]:
        steps = [
            re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
            for line in text.splitlines()
            if line.strip()
        ]
        if len(steps) == 1:
            sentence_steps = [part.strip() for part in re.split(r"(?<=[.!?])\s+|;\s*|\s*→\s*", steps[0]) if part.strip()]
            if len(sentence_steps) > 1:
                steps = sentence_steps
        if len(steps) > 4:
            steps = [*steps[:3], " ".join(steps[3:])]
        return steps

    def _draw_process(self, draw, text: str, box: Bounds, accent: str) -> int:
        left, top, right, bottom = box
        steps = self._process_steps(text)
        if not steps:
            return top
        gap = 16
        card_height = min(126, (bottom - top - gap * (len(steps) - 1)) // len(steps))
        if card_height < 62:
            raise ValueError("Process layout needs shorter copy or fewer steps")
        marker_x = left + 26
        card_left = left + 70
        for index in range(len(steps) - 1):
            y = top + index * (card_height + gap)
            next_y = top + (index + 1) * (card_height + gap)
            draw.line((marker_x, y + card_height // 2 + 22, marker_x, next_y + card_height // 2 - 22), fill=accent, width=3)
        for index, step in enumerate(steps):
            y = top + index * (card_height + gap)
            draw.rounded_rectangle((card_left, y, right, y + card_height), radius=18, fill="#15151b", outline=accent, width=3)
            marker_y = y + card_height // 2
            draw.ellipse((marker_x - 23, marker_y - 23, marker_x + 23, marker_y + 23), fill="#0d0d0f", outline=accent, width=3)
            number = f"{index + 1:02d}"
            number_font = _font(18, bold=True)
            number_box = draw.textbbox((0, 0), number, font=number_font)
            draw.text((marker_x - (number_box[2] - number_box[0]) // 2, marker_y - (number_box[3] - number_box[1]) // 2 - 2), number, font=number_font, fill=accent)
            self._carousel_text(draw, step, (card_left + 20, y + 8, right - 18, y + card_height - 8), 28, 18, "#f3eadb")
        return top + (len(steps) - 1) * (card_height + gap) + card_height

    def _carousel_annotation_box(self, layout, default_box):
        if layout is None:
            return default_box
        left = round(1080 * layout.x / 100)
        top = round(1350 * layout.y / 100)
        right = min(1040, left + round(1080 * layout.width / 100))
        right = max(left + 80, right)
        return left, top, right, min(1220, top + 220)

    def _carousel_annotation_font_size(self, layout):
        return layout.font_size if layout is not None else 30

    def _carousel_annotation(self, draw, text, box, accent, font_size=30):
        left, top, right, bottom = box
        if not text:
            return top
        minimum = min(font_size, max(18, int(font_size * 0.72)))
        text_bottom = self._carousel_text(draw, text, box, font_size, minimum, accent)
        underline_y = text_bottom + 7
        line_right = min(right - 8, left + 90)
        if underline_y <= bottom - 4 and line_right > left + 24:
            draw.line((left, underline_y, line_right, underline_y - 2), fill=accent, width=2)
            draw.line((left + 5, underline_y + 3, line_right - 12, underline_y + 1), fill=accent, width=1)
            return underline_y
        return text_bottom

    def target_geometry(
        self,
        template: PosterTemplate | str,
        size: PosterSize,
        *,
        headline_bottom: int | None = None,
    ) -> dict[str, Bounds]:
        """Expose deterministic named poster regions to composition tooling."""
        layout = template.layout_type if isinstance(template, PosterTemplate) else template
        width, height = self.dimensions(size)
        return self._geometry(layout, width, height, headline_bottom=headline_bottom)

    def _geometry(self, layout: str, width: int, height: int, *, headline_bottom: int | None = None) -> dict[str, Bounds]:
        margin = width // 12
        if layout == "big_lesson":
            headline = (margin, margin + 110, width - margin, int(height * 0.54))
            subheadline_top = int(height * 0.61)
            gap_top = (headline_bottom if headline_bottom is not None else int(height * 0.46)) + 38
            gap_bottom = subheadline_top - 40
            motif_height = min(int(height * 0.17), max(150, gap_bottom - gap_top))
            motif_top = gap_top + max(0, (gap_bottom - gap_top - motif_height) // 2)
            motif = (margin, motif_top, int(width * 0.90), motif_top + motif_height)
            subheadline = (margin, subheadline_top, width - margin, int(height * 0.72))
            robot = (int(width * 0.32), int(height * 0.83), int(width * 0.7), int(height * 0.99))
        elif layout == "split_statement":
            split = int(width * 0.57)
            headline = (margin, int(height * 0.16), split - margin, int(height * 0.7))
            subheadline = (margin, int(height * 0.73), split - margin, int(height * 0.91))
            motif = (margin, int(height * 0.54), split - margin, int(height * 0.71))
            robot = (int(split * 0.98), int(height * 0.25), int(width * 0.96), int(height * 0.83))
        else:
            headline = (margin, height // 5, int(width * 0.66), int(height * 0.67))
            subheadline = (margin, int(height * 0.68), int(width * 0.57), int(height * 0.82))
            motif = (margin, int(height * 0.52), int(width * 0.78), int(height * 0.70))
            robot = (int(width * 0.55), int(height * 0.62), int(width * 0.94), int(height * 0.98))
        geometry: dict[str, Bounds] = {
            "headline": headline,
            "subheadline": subheadline,
            "motif": motif,
            "robot-default": robot,
            "wordmark-safe-area": (0, int(height * 0.76), int(width * 0.40), height),
            # The campaign footer occupies the opposite lower corner so the
            # oversized, slightly bleeding wordmark has room to breathe.
            "footer": (int(width * 0.42), int(height * 0.84), width - margin, int(height * 0.96)),
        }
        if layout == "big_lesson":
            geometry.update({
                "annotation-1": (margin, max(margin + 80, motif[1] - 105), int(width * 0.56), max(margin + 120, motif[1] - 18)),
                "annotation-2": (int(width * 0.50), int(height * 0.735), width - margin, int(height * 0.815)),
            })
        else:
            geometry.update({
                "annotation-1": (margin, max(margin + 80, motif[1] - 105), int(width * 0.56), max(margin + 120, motif[1] - 18)),
                "annotation-2": (int(width * 0.50), int(height * 0.75), width - margin, int(height * 0.83)),
            })
        motif_left, motif_top, motif_right, motif_bottom = motif
        target_width = max(36, round((motif_right - motif_left) * 0.18))
        target_height = max(24, round((motif_bottom - motif_top) * 0.8))
        center_y = (motif_top + motif_bottom) // 2
        for name, fraction in (("motif-llm", 0.19), ("motif-tools", 0.50), ("motif-result", 0.81), ("motif-before", 0.27), ("motif-after", 0.73), ("motif-boundary", 0.42), ("motif-verify", 0.50), ("motif-stack", 0.50)):
            center_x = round(motif_left + (motif_right - motif_left) * fraction)
            geometry[name] = (
                max(motif_left, center_x - target_width // 2),
                max(motif_top, center_y - target_height // 2),
                min(motif_right, center_x + target_width // 2),
                min(motif_bottom, center_y + target_height // 2),
            )
        return geometry

    def _statement(self, draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue):
        geometry = self._geometry(template.layout_type, width, height)
        margin = width // 12
        draw.rectangle((margin, margin, margin + 180, margin + 18), fill=accent)
        draw.text((margin, margin + 45), "AI IS THICK", font=_font(32, bold=True), fill=blue)
        geometry["headline"] = self._headline(draw, concept.headline, geometry["headline"], cream)
        if concept.subheadline:
            geometry["subheadline"] = self._small_text(draw, concept.subheadline, geometry["subheadline"], blue)
        self._place_motif(image, concept, geometry["motif"], geometry)
        robot_box = self._render_robots(draw, image, concept, asset, secondary_asset, template, geometry, width, height, accent, blue)
        self._draw_footer(draw, concept, geometry, accent, blue)
        self._draw_annotation(draw, concept, asset, geometry, robot_box, accent, width, height, (int(width * 0.63), int(height * 0.1)), "left")

    def _editorial_image(self, draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue):
        """Give a detailed image enough area while keeping poster copy and mascot separate."""
        margin = width // 12
        image_top = round(height * 0.25)
        image_height = round((width - 2 * margin) * 512 / 1152)
        motif_box = (margin, image_top, width - margin, image_top + image_height)
        geometry = self._geometry("big_lesson", width, height)
        geometry.update({
            "headline": (margin, margin + 48, width - margin, image_top - 20),
            "motif": motif_box,
            "subheadline": (margin, motif_box[3] + 26, width - margin, motif_box[3] + 140),
            "annotation-1": (margin, motif_box[3] + 175, round(width * 0.53), motif_box[3] + 260),
            "annotation-2": (margin, motif_box[3] + 290, round(width * 0.53), motif_box[3] + 375),
            "robot-default": (round(width * 0.58), round(height * 0.62), round(width * 0.92), round(height * 0.87)),
            "footer": (round(width * 0.48), round(height * 0.92), width - margin, round(height * 0.98)),
        })
        draw.rectangle((margin, margin, margin + 150, margin + 12), fill=accent)
        self._headline(draw, concept.headline, geometry["headline"], cream)
        self._place_motif(image, concept, motif_box, geometry)
        if concept.subheadline:
            self._small_text(draw, concept.subheadline, geometry["subheadline"], blue)
        self._render_robots(draw, image, concept, asset, secondary_asset, template, geometry, width, height, accent, blue)
        self._draw_annotation_slots(draw, concept, asset, geometry, accent, width, height)
        self._draw_footer(draw, concept, geometry, accent, blue)

    def _big_lesson(self, draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue):
        margin = width // 12
        # Let the lesson lead. A serialised field-note masthead made this
        # expressive poster template read like a corporate report.
        draw.rectangle((margin, margin, margin + 150, margin + 12), fill=accent)
        headline_bounds = self._headline(draw, concept.headline, (margin, margin + 52, width - margin, int(height * 0.54)), cream)
        geometry = self._geometry(template.layout_type, width, height, headline_bottom=headline_bounds[3])
        geometry["headline"] = headline_bounds
        self._place_motif(image, concept, geometry["motif"], geometry)
        if concept.subheadline:
            geometry["subheadline"] = self._small_text(draw, concept.subheadline, geometry["subheadline"], blue)
        robot_box = self._render_robots(draw, image, concept, asset, secondary_asset, template, geometry, width, height, accent, blue)
        self._draw_footer(draw, concept, geometry, accent, blue)
        self._draw_annotation(draw, concept, asset, geometry, robot_box, accent, width, height, (int(width * 0.27), int(height * 0.78)), "right")

    def _split_statement(self, draw, image, concept, asset, secondary_asset, template, width, height, accent, cream, blue):
        split = int(width * 0.57)
        draw.rectangle((split, 0, width, height), fill="#15171c")
        draw.line((split, 0, split, height), fill=accent, width=7)
        margin = width // 12
        draw.text((margin, margin), "THE FIX", font=_font(30, bold=True), fill=accent)
        geometry = self._geometry(template.layout_type, width, height)
        geometry["headline"] = self._headline(draw, concept.headline, geometry["headline"], cream)
        if concept.subheadline:
            geometry["subheadline"] = self._small_text(draw, concept.subheadline, geometry["subheadline"], blue)
        self._place_motif(image, concept, geometry["motif"], geometry)
        robot_box = self._render_robots(draw, image, concept, asset, secondary_asset, template, geometry, width, height, accent, blue)
        self._draw_footer(draw, concept, geometry, accent, blue)
        self._draw_annotation(draw, concept, asset, geometry, robot_box, accent, width, height, (int(width * 0.62), int(height * 0.09)), "right")

    def _headline(self, draw, text: str, box: tuple[int, int, int, int], fill: str) -> Bounds:
        x, y, right, bottom = box
        max_width = max(12, right - x)
        size = max(42, min(116, max_width // 7))
        while size > 48 and _text_width(draw, text, _font(size, bold=True)) > max_width:
            size -= 4
        font = _font(size, bold=True)
        lines = _wrap(draw, text.upper(), font, max_width)
        rendered = "\n".join(lines)
        draw.multiline_text((x, y), rendered, font=font, fill=fill, spacing=max(6, size // 8))
        return draw.multiline_textbbox((x, y), rendered, font=font, spacing=max(6, size // 8))

    def _small_text(self, draw, text: str, box: tuple[int, int, int, int], fill: str) -> Bounds:
        x, y, right, _ = box
        font = _font(38)
        rendered = "\n".join(_wrap(draw, text, font, right - x))
        draw.multiline_text((x, y), rendered, font=font, fill=fill, spacing=8)
        return draw.multiline_textbbox((x, y), rendered, font=font, spacing=8)

    def _place_motif(self, image, concept: VisualConcept, box: tuple[int, int, int, int], geometry: dict[str, Bounds]) -> None:
        motif = concept.motif_json
        if isinstance(motif, dict) and motif.get("kind") in {"creative_svg", "creative_image"}:
            from app.schemas.visual import CreativeMotif

            creative = CreativeMotif.model_validate(motif)
            # The archived PNG is the exact still reviewed at generation time.
            generation_path = self.config.data_path / "motif_generations" / creative.generation_id / "record.json"
            import json
            from app.errors import ConflictError
            if not generation_path.is_file():
                raise ConflictError("Saved creative motif record is missing")
            record = json.loads(generation_path.read_text())
            png = generation_path.parent / record["selected_png"]
            if not png.is_file():
                raise ConflictError("Saved creative motif PNG is missing")
            with Image.open(png) as source:
                rendered = source.convert("RGBA")
            x, y, right, bottom = box
            if motif.get("kind") == "creative_image":
                rendered.thumbnail((max(1, right - x), max(1, bottom - y)), Image.Resampling.LANCZOS)
                x += (right - x - rendered.width) // 2
                y += (bottom - y - rendered.height) // 2
            else:
                rendered = rendered.resize((max(1, right - x), max(1, bottom - y)), Image.Resampling.LANCZOS)
            image.paste(rendered, (x, y), rendered)
            return
        if motif is None:
            motif = default_motif(concept.metaphor, concept.headline)
        try:
            visual_motif = normalize_motif(VisualMotif.model_validate(motif))
        except (TypeError, ValueError):
            visual_motif = default_motif(concept.metaphor, concept.headline)
        rendered = self.motif_service.render(visual_motif)
        x, y, right, bottom = box
        rendered = rendered.resize((max(1, right - x), max(1, bottom - y)), Image.Resampling.LANCZOS)
        paste_x = x + (right - x - rendered.width) // 2
        paste_y = y + (bottom - y - rendered.height) // 2
        image.paste(rendered, (paste_x, paste_y), rendered)
        positions = self.motif_service._positions(visual_motif)
        scale_x, scale_y = (right - x) / 960, (bottom - y) / 206
        for node in visual_motif.nodes:
            center_x, center_y = positions[node.id]
            node_width = (210 if visual_motif.kind != "agent_flow" else 194) * scale_x
            node_height = (64 if visual_motif.kind != "agent_flow" else 72) * scale_y
            geometry[f"motif-node:{node.id}"] = (round(x + center_x * scale_x - node_width / 2), round(y + center_y * scale_y - node_height / 2), round(x + center_x * scale_x + node_width / 2), round(y + center_y * scale_y + node_height / 2))


    def _interaction_overlays(self, draw, image, concept, geometry, robot_box: Bounds, accent: str, blue: str, composition: RobotComposition | None = None) -> None:
        composition = composition or self._composition(concept)
        if composition.mode in {"none", "free", "anchor"}:
            return
        target = geometry.get(composition.target)
        if composition.mode == "point" and target is not None:
            self._rough_arrow(draw, robot_box, target, accent, blue)
            self._target_highlight(image, draw, target, blue)
        elif composition.mode == "present" and target is not None:
            self._target_highlight(image, draw, target, blue)
        elif composition.mode in {"celebrate", "react"}:
            self._emphasis_marks(draw, robot_box, accent, blue, celebrate=composition.mode == "celebrate")

    def _rough_arrow(self, draw, source: Bounds, target: Bounds, accent: str, blue: str) -> None:
        sx, sy = _edge_point(source, target)
        tx, ty = _edge_point(target, source)
        draw.line((sx, sy, tx, ty), fill=accent, width=6)
        draw.line((sx + 3, sy - 3, tx + 5, ty - 2), fill=blue, width=2)
        angle = math.atan2(ty - sy, tx - sx)
        size = 24
        points = [
            (tx, ty),
            (tx - size * math.cos(angle - 0.55), ty - size * math.sin(angle - 0.55)),
            (tx - size * math.cos(angle + 0.55), ty - size * math.sin(angle + 0.55)),
        ]
        draw.polygon(points, fill=accent)

    def _target_highlight(self, image: Image.Image, draw, target: Bounds, accent: str) -> None:
        left, top, right, bottom = target
        red, green, blue = ImageColor.getrgb(accent)

        # Keep the focus treatment outside the content. A translucent wash
        # over a flattened motif changes the node's own colour and weakens its
        # label; the exterior ring gives emphasis without recolouring it.
        glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        glow_draw = ImageDraw.Draw(glow)
        glow_draw.rounded_rectangle(
            (left - 12, top - 10, right + 12, bottom + 10),
            radius=25,
            outline=(red, green, blue, 180),
            width=8,
        )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=12))
        image.paste(glow, (0, 0), glow)
        draw.rounded_rectangle((left - 14, top - 12, right + 14, bottom + 12), radius=24, outline=accent, width=4)
        draw.line((left + 18, bottom + 12, right - 18, bottom + 8), fill=accent, width=3)

    def _emphasis_marks(self, draw, robot: Bounds, accent: str, blue: str, *, celebrate: bool) -> None:
        left, top, right, bottom = robot
        cx, cy = (left + right) // 2, (top + bottom) // 2
        angles = (-2.5, -2.0, -1.55, -1.1, -0.65) if celebrate else (-2.3, -1.6, -0.9)
        radius = max(34, (right - left) // 2 + 18)
        for index, angle in enumerate(angles):
            inner, outer = radius - 18, radius + 12
            x1, y1 = cx + round(math.cos(angle) * inner), cy + round(math.sin(angle) * inner)
            x2, y2 = cx + round(math.cos(angle) * outer), cy + round(math.sin(angle) * outer)
            draw.line((x1, y1, x2, y2), fill=accent if index % 2 == 0 else blue, width=5)

    def _draw_footer(self, draw, concept, geometry: dict[str, Bounds], accent: str, blue: str) -> None:
        left, top, right, bottom = geometry["footer"]
        footer = (concept.footer or "").strip()
        if not footer:
            return
        draw.line((left, top - 14, right, top - 14), fill="#373039", width=2)
        font = _font(34, bold=True)
        lines = _wrap(draw, footer[:180], font, right - left)
        draw.multiline_text((left, top), "\n".join(lines[:2]), font=font, fill=blue, spacing=4)

    def _draw_annotation(self, draw, concept, asset, geometry: dict[str, Bounds], robot_box: Bounds, accent: str, width: int, height: int, default_position: tuple[int, int], default_tail: str) -> None:
        # Keep annotations independent from the robot. Older concepts expose
        # their legacy single annotation through the model property, so they are
        # upgraded visually without needing a data rewrite first.
        self._draw_annotation_slots(draw, concept, asset, geometry, accent, width, height)

    def _draw_annotation_slots(self, draw, concept, asset, geometry: dict[str, Bounds], accent: str, width: int, height: int) -> None:
        values = getattr(concept, "annotations", None) or []
        layouts = getattr(concept, "annotation_layouts", None) or []
        slots = ("annotation-1", "annotation-2")
        for index, (text, slot) in enumerate(zip(values[:2], slots)):
            safe_text = self._safe_annotation_text(str(text), asset)
            if safe_text:
                layout = layouts[index] if index < len(layouts) else None
                if layout:
                    from app.schemas.visual import AnnotationLayout

                    manual = AnnotationLayout.model_validate(layout)
                    left, top = round(width * manual.x / 100), round(height * manual.y / 100)
                    right = min(width - 12, left + round(width * manual.width / 100))
                    self._annotation_note(draw, safe_text, (left, top, right, height - 12), accent,
                                          font_size=manual.font_size, keep_inside=True)
                else:
                    self._annotation_note(draw, safe_text, geometry[slot], accent)

    def _annotation_note(self, draw, text: str, box: Bounds, fill: str, *, font_size: int = 42, keep_inside: bool = False) -> None:
        """Render a margin note as ink/chalk, never as a UI component.

        An annotation is supporting poster copy. It should feel like somebody
        wrote directly on the dark board after the main composition was made,
        rather than like a labelled control placed on top of it.
        """
        left, top, right, bottom = box
        font = _annotation_font(font_size)
        max_width = max(40, right - left - 10)
        lines = _wrap(draw, text[:160], font, max_width)
        line_text = "\n".join(lines[:2])
        spacing = 4
        text_box = draw.multiline_textbbox((left, top), line_text, font=font, spacing=spacing)
        text_width = text_box[2] - text_box[0]
        text_height = text_box[3] - text_box[1]
        if keep_inside:
            top = max(0, min(top, bottom - text_height - font_size // 2 - 18))

        # A dark, imperfect offset gives the ink a little texture and keeps it
        # readable over the grid without trapping it in a bordered rectangle.
        draw.multiline_text(
            (left + 2, top + 2), line_text, font=font, fill="#0d0d0f", spacing=spacing,
            stroke_width=1, stroke_fill="#0d0d0f",
        )
        draw.multiline_text((left, top), line_text, font=font, fill=fill, spacing=spacing)
        draw.multiline_text((left + 1, top), line_text, font=font, fill=fill, spacing=spacing)

        # A loose underline and tiny hand-drawn spark make the note belong to
        # the poster language without competing with the headline.
        underline_y = min(bottom - 5, top + text_height + 7)
        underline_right = min(right - 8, left + max(36, text_width - 4))
        if underline_right > left + 20:
            draw.line((left + 3, underline_y, underline_right, underline_y - 2), fill=fill, width=2)
            draw.line((left + 8, underline_y + 3, underline_right - 10, underline_y + 1), fill=fill, width=1)
        spark_x = min(right - 12, left + text_width + 18)
        spark_y = min(bottom - 12, top + max(18, text_height // 2))
        if spark_x > left + 24:
            draw.line((spark_x - 7, spark_y, spark_x + 7, spark_y), fill=fill, width=2)
            draw.line((spark_x, spark_y - 7, spark_x, spark_y + 7), fill=fill, width=2)

    def _safe_annotation(self, concept: VisualConcept, asset: Asset) -> str | None:
        return self._safe_annotation_text((concept.annotation or "").strip(), asset)

    def _safe_annotation_text(self, annotation: str, asset: Asset) -> str | None:
        if not annotation:
            return None
        normalize = lambda value: "".join(character for character in value.casefold() if character.isalnum())
        asset_identifiers = {asset.key, asset.name}
        if asset.file_path:
            asset_identifiers.add(Path(asset.file_path).stem)
        if normalize(annotation) in {normalize(value) for value in asset_identifiers}:
            return None
        return annotation

    def _annotation(
        self,
        draw,
        text: str,
        position: tuple[int, int],
        fill: str,
        *,
        tail_side: str = "left",
    ) -> None:
        """Draw a light rough-ink callout, not a clean UI label."""
        font = _annotation_font(28)
        x, y = position
        max_width = 290
        lines = _wrap(draw, text[:72], font, max_width)
        line_text = "\n".join(lines[:3])
        text_box = draw.multiline_textbbox((0, 0), line_text, font=font, spacing=2)
        text_width = text_box[2] - text_box[0]
        text_height = text_box[3] - text_box[1]
        pad_x, pad_y = 18, 11
        left, top = x - pad_x, y - pad_y
        right, bottom = x + text_width + pad_x, y + text_height + pad_y

        # Two fine, slightly offset strokes retain the hand-drawn feel without
        # making the annotation compete with the main statement.
        draw.rounded_rectangle((left, top, right, bottom), radius=16, fill="#0d0d0f", outline=fill, width=3)
        draw.rounded_rectangle((left + 4, top - 2, right - 3, bottom + 3), radius=18, outline=fill, width=1)
        if tail_side == "right":
            tail = [(right - 64, bottom - 2), (right - 28, bottom + 27), (right - 80, bottom + 7)]
            join = (right - 78, bottom + 7, right - 63, bottom - 3)
        else:
            tail = [(left + 64, bottom - 2), (left + 28, bottom + 27), (left + 80, bottom + 7)]
            join = (left + 78, bottom + 7, left + 63, bottom - 3)
        draw.polygon(tail, fill="#0d0d0f", outline=fill)
        draw.line(join, fill=fill, width=2)
        draw.multiline_text((x, y), line_text, font=font, fill=fill, spacing=2)

    def _render_robots(self, draw, image, concept, asset, secondary_asset, template, geometry, width, height, accent, blue) -> Bounds:
        primary_box = self._render_robot(image, concept, asset, template, geometry, width, height, blue)
        self._interaction_overlays(draw, image, concept, geometry, primary_box, accent, blue)
        if secondary_asset is not None:
            second_composition = self._secondary_composition(concept)
            second_box = self._render_robot(
                image, concept, secondary_asset, template, geometry, width, height, blue,
                composition=second_composition,
            )
            self._interaction_overlays(draw, image, concept, geometry, second_box, accent, blue, second_composition)
        return primary_box

    def _render_robot(self, image, concept, asset, template, geometry, width, height, blue, *, composition: RobotComposition | None = None) -> Bounds:
        composition = composition or self._composition(concept)
        is_progress_target = composition.target == "footer" and "progress-indicator" in geometry
        target = (
            geometry["progress-indicator"]
            if is_progress_target
            else geometry.get(composition.target, geometry["motif"])
        )
        return self._robot(
            image,
            asset,
            template=template,
            composition=composition,
            target_bounds=target,
            default_bounds=geometry["robot-default"],
            geometry=geometry,
            poster_dimensions=(width, height),
            blue=blue,
            progress_indicator=is_progress_target,
        )

    def _composition(self, concept) -> RobotComposition:
        raw = getattr(concept, "robot_composition_json", None) or getattr(concept, "robot_composition", None) or {}
        try:
            return RobotComposition.model_validate(raw)
        except (TypeError, ValueError):
            return RobotComposition()

    def _secondary_composition(self, concept) -> RobotComposition:
        raw = getattr(concept, "secondary_robot_composition_json", None)
        try:
            return RobotComposition.model_validate(raw) if raw else RobotComposition(
                mode="free", position_x=72, position_y=72, scale=0.8,
            )
        except (TypeError, ValueError):
            return RobotComposition(mode="free", position_x=72, position_y=72, scale=0.8)

    def _robot(
        self,
        image: Image.Image,
        asset: Asset,
        *,
        template: PosterTemplate,
        composition: RobotComposition,
        target_bounds: Bounds,
        default_bounds: Bounds,
        geometry: dict[str, Bounds],
        poster_dimensions: tuple[int, int],
        blue: str,
        progress_indicator: bool = False,
    ) -> Bounds:
        """Apply bounded transforms before compositing an interactive robot."""
        if composition.mode == "none":
            return self._robot_legacy(image, asset, default_bounds, blue)
        width, height = poster_dimensions
        metadata = self._asset_metadata(asset)
        box = self._interaction_box(
            asset, composition, target_bounds, default_bounds, width, height,
            progress_indicator=progress_indicator,
        )
        box_width = max(1, box[2] - box[0])
        box_height = max(1, box[3] - box[1])
        source = self._asset_image(asset) or self._fallback_robot_image(box_width, box_height, blue)
        source.thumbnail((box_width, box_height), Image.Resampling.LANCZOS)
        scale = max(0.5, min(1.5, composition.scale))
        source = source.resize((max(1, round(source.width * scale)), max(1, round(source.height * scale))), Image.Resampling.LANCZOS)
        if composition.flip and metadata.allow_flip is not False:
            source = source.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if composition.rotation:
            source = source.rotate(composition.rotation, resample=Image.Resampling.BICUBIC, expand=True)

        margin = width // 12
        safe = (margin, margin, width - margin, height - margin)
        max_width = safe[2] - safe[0]
        max_height = safe[3] - safe[1]
        if source.width > max_width or source.height > max_height:
            ratio = min(max_width / source.width, max_height / source.height)
            source = source.resize((max(1, round(source.width * ratio)), max(1, round(source.height * ratio))), Image.Resampling.LANCZOS)
        if composition.mode == "free":
            center_x = round(width * composition.position_x / 100)
            center_y = round(height * composition.position_y / 100)
        else:
            center_x = (box[0] + box[2]) // 2 + composition.offset_x
            center_y = (box[1] + box[3]) // 2 + composition.offset_y
        left = max(safe[0], min(center_x - source.width // 2, safe[2] - source.width))
        top = max(safe[1], min(center_y - source.height // 2, safe[3] - source.height))
        actual = (left, top, left + source.width, top + source.height)
        if composition.mode != "free" and _intersects(actual, geometry["wordmark-safe-area"]):
            if progress_indicator:
                wordmark_right = geometry["wordmark-safe-area"][2]
                shifted_left = max(safe[0], wordmark_right + 12)
                if shifted_left + source.width <= safe[2]:
                    left = shifted_left
                    actual = (left, top, left + source.width, top + source.height)
            else:
                shifted_top = geometry["wordmark-safe-area"][1] - source.height - 16
                if shifted_top >= safe[1]:
                    top = shifted_top
                    actual = (left, top, left + source.width, top + source.height)
        image.paste(source, (actual[0], actual[1]), source)
        return actual

    def _interaction_box(self, asset, composition, target_bounds, default_bounds, width, height, *, progress_indicator: bool = False) -> Bounds:
        default_width = default_bounds[2] - default_bounds[0]
        default_height = default_bounds[3] - default_bounds[1]
        if composition.target == "none":
            return default_bounds
        target_left, target_top, target_right, target_bottom = target_bounds
        target_center_x = (target_left + target_right) // 2
        target_center_y = (target_top + target_bottom) // 2
        metadata = self._asset_metadata(asset)
        if progress_indicator:
            scale = max(0.5, min(1.5, composition.scale))
            robot_width = max(1, round(default_width * scale))
            robot_height = max(1, round(default_height * scale))
            inset = min(robot_width // 2, max(1, (target_right - target_left) // 4))
            if composition.side == "left":
                center_x = target_left + inset
            elif composition.side == "right":
                center_x = target_right - inset
            else:
                center_x = target_center_x
            center_y = target_top - 20 - robot_height // 2
            margin = width // 12
            center_x = max(margin + robot_width // 2, min(center_x, width - margin - robot_width // 2))
            center_y = max(margin + robot_height // 2, min(center_y, height - margin - robot_height // 2))
            return (
                center_x - default_width // 2,
                center_y - default_height // 2,
                center_x + default_width // 2,
                center_y + default_height // 2,
            )
        side = composition.side if composition.side != "center" else (metadata.preferred_side or "center")
        if composition.target.startswith("motif-"):
            if side == "left":
                center_x = target_center_x - round(default_width * 0.30)
            elif side == "right":
                center_x = target_center_x + round(default_width * 0.30)
            else:
                center_x = target_center_x
            anchor_offset = default_height // 2 + 14 if metadata.anchor != "center" else 0
            center_y = target_center_y + anchor_offset
        elif side == "left":
            center_x, center_y = target_left - default_width // 3, target_center_y
        elif side == "right":
            center_x, center_y = target_right + default_width // 3, target_center_y
        else:
            center_x, center_y = target_center_x, target_center_y + default_height // 2 + 14
        margin = width // 12
        center_x = max(margin + default_width // 2, min(center_x, width - margin - default_width // 2))
        center_y = max(margin + default_height // 2, min(center_y, height - margin - default_height // 2))
        return (center_x - default_width // 2, center_y - default_height // 2, center_x + default_width // 2, center_y + default_height // 2)

    def _fallback_robot_image(self, width: int, height: int, blue: str) -> Image.Image:
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        cx = width // 2
        body_width = max(100, width * 2 // 3)
        body_left, body_right = cx - body_width // 2, cx + body_width // 2
        head_top, head_bottom = height // 12, height * 5 // 12
        draw.ellipse((body_left, head_top, body_right, head_bottom), fill="#e7e5df", outline=blue, width=7)
        screen = (body_left + body_width // 8, head_top + (head_bottom-head_top)//4, body_right - body_width // 8, head_bottom - (head_bottom-head_top)//5)
        draw.rounded_rectangle(screen, radius=24, fill="#10151e", outline="#57d9ff", width=5)
        draw.ellipse((screen[0] + body_width // 5, screen[1] + 34, screen[0] + body_width // 5 + 18, screen[1] + 52), fill=blue)
        draw.ellipse((screen[2] - body_width // 5 - 18, screen[1] + 34, screen[2] - body_width // 5, screen[1] + 52), fill=blue)
        body_top = head_bottom - 8
        draw.rounded_rectangle((body_left - 20, body_top, body_right + 20, height), radius=42, fill="#bfc4c8", outline=blue, width=7)
        draw.line((cx, body_top + 40, cx, height - 34), fill="#8e969c", width=5)
        return image

    def _asset_metadata(self, asset: Asset) -> RobotAssetMetadata:
        try:
            return RobotAssetMetadata.model_validate(asset.metadata_json or {})
        except (TypeError, ValueError):
            return RobotAssetMetadata()

    def _robot_legacy(self, image, asset: Asset, box: Bounds, blue: str) -> Bounds:
        x, y, right, bottom = box
        source = self._asset_image(asset)
        if source is not None:
            source.thumbnail((right - x, bottom - y), Image.Resampling.LANCZOS)
            paste_x = x + (right - x - source.width) // 2
            paste_y = y + (bottom - y - source.height) // 2
            image.paste(source, (paste_x, paste_y), source if source.mode == "RGBA" else None)
            return (paste_x, paste_y, paste_x + source.width, paste_y + source.height)
        draw = ImageDraw.Draw(image)
        cx = (x + right) // 2
        body_width = max(100, (right - x) * 2 // 3)
        body_left = cx - body_width // 2
        body_right = cx + body_width // 2
        head_top = y + (bottom - y) // 12
        head_bottom = y + (bottom - y) * 5 // 12
        draw.ellipse((body_left, head_top, body_right, head_bottom), fill="#e7e5df", outline=blue, width=7)
        screen = (body_left + body_width // 8, head_top + (head_bottom-head_top)//4, body_right - body_width // 8, head_bottom - (head_bottom-head_top)//5)
        draw.rounded_rectangle(screen, radius=24, fill="#10151e", outline="#57d9ff", width=5)
        draw.ellipse((screen[0] + body_width // 5, screen[1] + 34, screen[0] + body_width // 5 + 18, screen[1] + 52), fill=blue)
        draw.ellipse((screen[2] - body_width // 5 - 18, screen[1] + 34, screen[2] - body_width // 5, screen[1] + 52), fill=blue)
        body_top = head_bottom - 8
        draw.rounded_rectangle((body_left - 20, body_top, body_right + 20, bottom), radius=42, fill="#bfc4c8", outline=blue, width=7)
        draw.line((cx, body_top + 40, cx, bottom - 34), fill="#8e969c", width=5)
        draw.arc((cx - 62, body_top + 50, cx + 62, body_top + 145), 10, 170, fill="#17191d", width=5)
        draw.line((body_left - 20, body_top + 80, body_left - 110, body_top + 160), fill="#bfc4c8", width=28)
        draw.line((body_right + 20, body_top + 80, body_right + 110, body_top + 20), fill="#bfc4c8", width=28)
        return box

    def _asset_image(self, asset: Asset) -> Image.Image | None:
        if not asset.file_path:
            return None
        path = Path(asset.file_path)
        if not path.is_absolute():
            path = self.config.data_path / path
        try:
            if not path.is_file():
                return None
            with Image.open(path) as source:
                return source.convert("RGBA")
        except (OSError, ValueError):
            return None

    def _wordmark(self, image: Image.Image, width: int, height: int) -> None:
        """Place the transparent brand lockup in a consistent, copy-safe corner."""
        try:
            if not self.config.wordmark_path.is_file():
                return
            with Image.open(self.config.wordmark_path) as source:
                wordmark = source.convert("RGBA")
        except (OSError, ValueError):
            return

        # Keep the supplied lockup intact: it is a deliberately composed mark,
        # not a tile or a background treatment. The lower-left safe area stays
        # clear of the robot in all current templates.
        # Make the mark a real lower-left graphic element: it is intentionally
        # oversized and clipped by the page edge instead of sitting in a safe box.
        target_width = min(int(width * 0.38), 460)
        target_height = max(1, round(wordmark.height * target_width / wordmark.width))
        wordmark = wordmark.resize((target_width, target_height), Image.Resampling.LANCZOS)
        # Keep the enlarged mark below the cyan subheadline. The small inset
        # leaves it grounded at the bottom while preserving the intentional bleed.
        bottom_inset = max(12, int(height * 0.0125))
        wordmark_x = -int(target_width * 0.10)
        image.paste(wordmark, (wordmark_x, height - bottom_inset - target_height), wordmark)


def _intersects(first: Bounds, second: Bounds) -> bool:
    return first[0] < second[2] and first[2] > second[0] and first[1] < second[3] and first[3] > second[1]


def _edge_point(box: Bounds, toward: Bounds) -> tuple[int, int]:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    tx, ty = (toward[0] + toward[2]) / 2, (toward[1] + toward[3]) / 2
    dx, dy = tx - cx, ty - cy
    if abs(dx) * (box[3] - box[1]) > abs(dy) * (box[2] - box[0]):
        return (box[2] if dx >= 0 else box[0], round(cy + dy * (box[2] - box[0]) / max(1, abs(dx) * 2)))
    return (round(cx + dx * (box[3] - box[1]) / max(1, abs(dy) * 2)), box[3] if dy >= 0 else box[1])


def _color(value: object, fallback: str) -> str:
    if isinstance(value, str) and value.startswith("#") and len(value) in {4, 7}:
        return value
    return fallback


def _annotation_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    # AppleStorm is available in the local runtime and gives the annotation
    # layer the loose marker/chalk character used by the brand reference.
    candidates = [
        "/usr/local/share/fonts/custom/ApplestormChalkboard-PdPP.otf",
        "/usr/local/share/fonts/custom/ApplestormChalkboardItalic-LvPy.otf",
        "/usr/local/share/fonts/custom/ApplestormRegular-W9O9.otf",
        "/usr/local/share/fonts/custom/ApplestormRegularItalic-awVJ.otf",
        "/usr/share/fonts/opentype/urw-base35/Z003-MediumItalic.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return _font(size)


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    ]
    for path in paths:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font) -> int:
    return draw.textbbox((0, 0), text, font=font)[2]


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    result: list[str] = []
    for paragraph in text.splitlines() or [text]:
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if line and _text_width(draw, candidate, font) > max_width:
                result.append(line)
                line = word
            else:
                line = candidate
        if line:
            result.append(line)
    return result or [""]


def _wrap_balanced(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    """Balance carousel line breaks and avoid orphaned final words."""
    result: list[str] = []
    weak_endings = {"a", "an", "and", "as", "at", "because", "but", "by", "for", "from", "if", "in", "into", "of", "on", "or", "that", "the", "to", "with"}
    # Textareas commonly use single newlines to separate sentences. Treat those
    # as normal spaces so the visual line breaks are balanced across the body;
    # blank lines still mark intentional paragraph breaks.
    paragraphs = re.split(r"\n\s*\n", text.strip()) if text.strip() else [text]
    for paragraph in paragraphs:
        words = paragraph.split()
        if not words:
            continue
        count = len(words)
        costs = [float("inf")] * (count + 1)
        layouts: list[list[str] | None] = [None] * (count + 1)
        costs[count] = 0
        layouts[count] = []
        for start in range(count - 1, -1, -1):
            line_words: list[str] = []
            for end in range(start + 1, count + 1):
                line_words.append(words[end - 1])
                line = " ".join(line_words)
                width = _text_width(draw, line, font)
                if width > max_width and end > start + 1:
                    break
                suffix = layouts[end]
                if suffix is None:
                    continue
                final = end == count
                slack = max(0, max_width - width)
                line_cost = slack * slack * (0.28 if final else 1.0)
                if count > 1 and width < max_width * 0.34:
                    shortfall = max_width * 0.34 - width
                    line_cost += shortfall * shortfall * (2.0 if final else 0.5)
                ending = words[end - 1].lower().strip(".,:;!?()[]{}\"'")
                if not final and ending in weak_endings:
                    line_cost += max_width * max_width * 0.12
                candidate_cost = line_cost + costs[end]
                if candidate_cost < costs[start]:
                    costs[start] = candidate_cost
                    layouts[start] = [line, *suffix]
        result.extend(layouts[0] or words)
    return result or [""]
