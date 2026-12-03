export type AssetType = "robot" | "background" | "poster" | "screenshot" | "reference";

export interface Asset {
  id: number;
  key: string;
  name: string;
  type: AssetType;
  category: string;
  file_path: string | null;
  tags: string[];
  approved: boolean;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface PosterTemplate {
  id: number;
  key: string;
  name: string;
  layout_type: string;
  template_config_json: Record<string, unknown>;
  active: boolean;
  created_at: string;
  updated_at: string;
}


export type RobotInteractionMode = "none" | "free" | "anchor" | "present" | "react" | "celebrate" | "point";
export type RobotInteractionTarget = string;
export type RobotPreferredSide = "left" | "right" | "center";

export interface RobotComposition {
  mode: RobotInteractionMode;
  target: RobotInteractionTarget;
  side: RobotPreferredSide;
  flip: boolean;
  scale: number;
  rotation: number;
  offset_x: number;
  offset_y: number;
  position_x?: number;
  position_y?: number;
}

export type MotifKind = "agent_flow" | "context_boundary" | "verification_loop" | "tool_stack" | "before_after" | "creative_svg" | "creative_image";
export type MotifNodeRole = "context" | "agent" | "mcp" | "tool" | "result" | "verify" | "before" | "after" | "inside" | "outside" | "layer" | "neutral";

export interface VisualMotifNode {
  id: string;
  label: string;
  role: MotifNodeRole;
}

export interface VisualMotifEdge {
  source: string;
  target: string;
  label: string | null;
}

export interface VisualMotif {
  kind: MotifKind;
  generation_id?: string;
  review_status?: "passed" | "review_unavailable" | "needs_user_review";
  recovery_note?: string | null;
  title: string;
  caption?: string | null;
  nodes: VisualMotifNode[];
  edges: VisualMotifEdge[];
  accent_node?: string | null;
  boundary_label?: string | null;
  before_label?: string | null;
  after_label?: string | null;
}

export interface AnnotationLayout {
  x: number;
  y: number;
  width: number;
  font_size: number;
}

export interface VisualConcept {
  id: number;
  package_id: number;
  version: number;
  metaphor: string;
  motif_prompt: string | null;
  motif: VisualMotif | null;
  desired_pose_tags: string[];
  robot_asset_id: number;
  template_id: number;
  headline: string;
  subheadline: string | null;
  annotation: string | null;
  annotations: string[];
  annotation_layouts?: (AnnotationLayout | null)[];
  footer: string | null;
  robot_composition: RobotComposition;
  secondary_robot_asset_id: number | null;
  secondary_robot_composition: RobotComposition | null;
  status: "draft" | "approved";
  created_at: string;
  updated_at: string;
  approved_at: string | null;
  robot_asset: Asset;
  template: PosterTemplate;
}

export interface PosterExport {
  id: number;
  package_id: number;
  visual_concept_id: number;
  size: "1080x1350" | "1080x1080";
  width: number;
  height: number;
  file_path: string;
  download_url: string;
  created_at: string;
}

export interface VisualCopyOption {
  label: string;
  annotations: string[];
  annotation_layouts?: (AnnotationLayout | null)[];
  footer: string;
}

export interface VisualCopyOptions {
  options: VisualCopyOption[];
}
