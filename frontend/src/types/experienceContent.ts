import type { VisualConcept } from "./visual";
import type { CarouselVersion } from "./carousel";
export type PosterContent = Omit<VisualConcept, "id" | "package_id" | "version" | "status" | "created_at" | "updated_at" | "approved_at" | "robot_asset" | "template" | "secondary_robot_asset_id" | "secondary_robot_composition">;
export interface CaptionContent { hook: string; personal_context: string; what_happened: string; what_changed: string; takeaway: string; body: string }
export interface CaptionVersion { id: number; version: number; status: string; content: CaptionContent }
export interface PosterVersion { id: number; version: number; status: string; content: PosterContent; export_url: string | null }
export interface ExperiencePublication { id: number; platform: "linkedin"; url: string; published_at: string }
export interface ExperiencePackage { id: number; experience_id: number; format: "poster" | "carousel"; status: "drafting" | "approved" | "ready" | "published"; outline: string | null; current_caption_version_id: number | null; current_visual_version_id: number | null; approved_at?: string | null; published_at?: string | null; publications?: ExperiencePublication[]; captions: CaptionVersion[]; posters: PosterVersion[]; carousels?: CarouselVersion[] }
export interface ExperienceLibraryPackage { id: number; format: "poster" | "carousel"; status: ExperiencePackage["status"]; approved_at: string | null; published_at: string | null; publications: ExperiencePublication[] }
export type ExperienceLibraryItem = import("./experience").Experience & { packages: ExperienceLibraryPackage[] };
export type ClaimType = "documented_fact" | "user_recollection" | "inference" | "unverified_outcome";
export interface StoryReview { id: number; questions: { field: string; question: string; claim_type: ClaimType; status: string; answer: string | null }[] }
