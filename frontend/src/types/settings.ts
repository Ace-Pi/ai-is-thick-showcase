export interface VisualSettings {
  background: string;
  primary_text: string;
  accent: string;
  robot_light: string;
  robot: string;
  annotations: string;
}

export interface BrandSettings {
  series_name: string;
  thesis: string;
  tone: string[];
  avoid: string[];
  must: string[];
  visual: VisualSettings;
  poster_sizes: string[];
  human_approval_required: boolean;
  automatic_publishing: boolean;
}

export interface StorageSettings {
  data_path: string;
  export_path: string;
}

export interface SettingsResponse {
  brand: BrandSettings | null;
  storage: StorageSettings;
}

export interface BootstrapStatus {
  lesson_count: number;
  series_count: number;
  series_item_count: number;
  brand_configured: boolean;
}
