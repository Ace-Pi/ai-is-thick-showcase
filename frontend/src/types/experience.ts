export const storyFields = ["what_i_was_trying_to_do", "what_went_wrong", "what_i_tried", "what_fixed_it", "why_fix_worked", "what_i_learned", "where_used"] as const;
export interface Experience {
  id: number; key: string; title: string; project: string | null; category: string | null;
  summary: string | null; status: "draft" | "active" | "archived";
  evidence_strength: string | null;
  what_i_was_trying_to_do: string | null; what_went_wrong: string | null;
  what_i_tried: string | null; what_fixed_it: string | null; why_fix_worked: string | null;
  what_i_learned: string | null; where_used: string | null;
}
export interface ExperienceDetail extends Experience {
  evidence: { id: number; type: string; title: string; reference: string | null; description: string | null; commit_sha: string | null; file_path: string | null }[];
  lesson_links: { id: number; lesson_id: number; relationship_type: string }[];
}
