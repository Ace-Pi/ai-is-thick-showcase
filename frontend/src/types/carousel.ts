import type { AnnotationLayout, RobotComposition, VisualMotif } from "./visual";
export interface SlideContent {
  headline: string; body: string; annotation: string | null;
  slide_role: string; visual_type: string; desired_pose_tags: string[];
  robot_asset_id: number; secondary_robot_asset_id?: number | null; template_id: number;
  robot_composition: RobotComposition; secondary_robot_composition?: RobotComposition | null;
  annotation_layout?: AnnotationLayout | null; motif_prompt?: string | null; motif: VisualMotif | null;
}
export interface CarouselSlide { id: number; position: number; content: SlideContent; approved_at: string | null }
export interface CarouselVersion { id: number; package_id: number; version: number; title: string; carousel_type: string; status: string; outline_approved_at: string | null; approved_at: string | null; slides: CarouselSlide[]; exports: Record<string, string> }
