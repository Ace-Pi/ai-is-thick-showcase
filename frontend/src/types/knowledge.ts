export type LessonStatus = "unused" | "used" | "archived";
export type SeriesItemStatus = "planned" | "drafting" | "approved" | "ready" | "published";

export interface Lesson {
  id: number;
  key: string;
  title: string;
  summary: string;
  category: string;
  project: string | null;
  status: LessonStatus;
  content_potential: "low" | "medium" | "high";
  trying_to_do: string | null;
  what_went_wrong: string | null;
  what_tried: string | null;
  what_fixed_it: string | null;
  why_fix_worked: string | null;
  what_learned: string | null;
  where_used: string | null;
  tags: string[];
  evidence_strength: "low" | "medium" | "high" | null;
  used_count: number;
  series_use_count: number;
  series_count: number;
  created_at: string;
  updated_at: string;
}

export interface Evidence {
  id: number;
  lesson_id: number;
  source_id: number | null;
  type: string;
  title: string;
  reference: string | null;
  description: string | null;
  source_url: string | null;
  commit_sha: string | null;
  file_path: string | null;
  created_at: string;
}

export interface LessonDetail extends Lesson {
  evidence: Evidence[];
  series_uses: Array<{
    id: number;
    series_id: number;
    series_name: string;
    season: number;
    position: number;
    working_title: string;
    status: string;
  }>;
}

export interface LessonList {
  items: Lesson[];
  total: number;
}

export type LessonStructureSuggestion = Pick<Lesson, "trying_to_do" | "what_went_wrong" | "what_tried" | "what_fixed_it" | "why_fix_worked" | "what_learned" | "where_used"> & { evidence_quotes: Partial<Record<"trying_to_do" | "what_went_wrong" | "what_tried" | "what_fixed_it" | "why_fix_worked" | "what_learned" | "where_used", string[]>> };

export interface Candidate {
  id: number;
  rough_text: string;
  source_id: number | null;
  suggested_lesson_json: Record<string, unknown> | null;
  status: "pending" | "accepted" | "dismissed";
  accepted_lesson_id: number | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface Source {
  id: number;
  type: string;
  name: string;
  external_id: string | null;
  last_scanned_ref: string | null;
  metadata_json: Record<string, unknown>;
  last_scanned_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SeriesItem {
  id: number;
  position: number;
  working_title: string;
  status: SeriesItemStatus;
  lesson: Pick<Lesson, "id" | "key" | "title" | "category" | "project">;
}

export interface Series {
  id: number;
  name: string;
  description: string | null;
  season: number;
  status: string;
  items: SeriesItem[];
}

export interface DashboardSummary {
  lesson_count: number;
  unused_lessons: number;
  drafts: number;
  ready: number;
  published: number;
  next_planned_item: {
    series_id: number;
    series_item_id: number;
    position: number;
    working_title: string;
    lesson_id: number;
  } | null;
  total_experiences: number;
  experiences_needing_review: number;
  ready_experience_posters: number;
  ready_experience_carousels: number;
  published_experience_packages: number;
  next_planned_post: {
    track: "general_lesson" | "personal_experience";
    package_id: number;
    title: string;
    format: string;
    planned_date: string;
  } | null;
}
