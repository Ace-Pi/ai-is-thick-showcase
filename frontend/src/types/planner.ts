export type ContentTrack = "general_lesson" | "personal_experience";
export interface SchedulePackageOption {
  track: ContentTrack;
  package_id: number;
  experience_id: number | null;
  title: string;
  format: string;
  status: "ready";
}
export interface ContentScheduleEntry {
  id: number;
  track: ContentTrack;
  package_id: number;
  experience_id: number | null;
  title: string;
  format: string;
  package_status: string;
  planned_date: string;
  status: "planned" | "published";
  notes: string | null;
  created_at: string;
  updated_at: string;
}
export interface ContentPublicationHistory {
  track: ContentTrack;
  package_id: number;
  experience_id: number | null;
  title: string;
  format: string;
  platform: "linkedin" | "x";
  url: string;
  published_at: string;
}
export interface ContentPlannerData {
  available_packages: SchedulePackageOption[];
  entries: ContentScheduleEntry[];
  publications: ContentPublicationHistory[];
}
