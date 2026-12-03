import type { Lesson } from "./knowledge";
import type { PosterExport, VisualConcept } from "./visual";

export interface AngleSuggestion {
  hook: string;
  angle: string;
  core_message: string;
  story_angle: string;
  takeaway: string;
}

export interface AngleSet {
  id: number;
  version: number;
  angles: AngleSuggestion[];
  selected_index: number | null;
  selected_angle: AngleSuggestion | null;
  status: "draft" | "approved";
  generated_at: string;
  approved_at: string | null;
}

export interface ContentBrief {
  hook: string;
  problem: string;
  discovery: string;
  fix: string;
  rule: string;
  takeaway: string;
}

export interface BriefVersion {
  id: number;
  version: number;
  angle_set_id: number;
  content: ContentBrief;
  status: "draft" | "approved";
  created_at: string;
  approved_at: string | null;
}

export interface PlatformDraft {
  platform: "linkedin" | "x";
  title: string | null;
  body: string;
}

export interface DraftVersion {
  id: number;
  platform: "linkedin" | "x";
  version: number;
  content: PlatformDraft;
  status: "draft" | "approved";
  created_at: string;
  approved_at: string | null;
}

export interface ContentSeriesItem {
  id: number;
  position: number;
  working_title: string;
  status: string;
  series_id: number;
  series_name: string;
  season: number;
}

export interface ContentPackage {
  id: number;
  status: "drafting" | "approved" | "ready" | "published";
  selected_visual_concept_id: number | null;
  lesson: Lesson;
  series_item: ContentSeriesItem | null;
  updated_at: string;
  approved_at: string | null;
  published_at: string | null;
  publication_platforms: Array<"linkedin" | "x">;
  angle_sets: AngleSet[];
  brief_versions: BriefVersion[];
  draft_versions: DraftVersion[];
  visual_concepts: VisualConcept[];
  poster_exports: PosterExport[];
  publications: Publication[];
}

export interface Publication {
  id: number;
  platform: "linkedin" | "x";
  url: string;
  published_at: string;
}
