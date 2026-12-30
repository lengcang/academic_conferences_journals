export type CategoryType =
  | "intl_conf"
  | "intl_journal_si"
  | "intl_journal_rolling"
  | "domestic_cn"
  | "industry_testing";

export interface VenueItem {
  id: string;
  slug: string;
  name: string;
  full_name: string;
  category: CategoryType;
  url: string;
  sub_fields: string[];
  rank: Record<string, string>;
  year: number | null;
  track: string;
  cycle: string;
  is_rolling: boolean;
  abstract_deadline_bjt: string | null;
  abstract_deadline_raw: string | null;
  full_deadline_bjt: string | null;
  full_deadline_raw: string | null;
  deadline_tbd: boolean;
  estimated_month: string | null;
  time_estimated: boolean;
  conference_date: string;
  place: string;
  comment: string;
  source: string;
  default_subscribed: boolean;
  is_custom: boolean;
  parse_status: "ok" | "manual" | "estimated" | "needs_review" | "failed";
  last_checked_bjt: string;
}

export interface DeadlinesResponse {
  generated_at_bjt: string;
  timezone: string;
  total: number;
  venues: VenueItem[];
  kv_connected?: boolean;
  mode?: string;
}

export interface SourceHealth {
  source: string;
  label: string;
  status: "ok" | "warn" | "error" | "skipped";
  count: number;
  message: string;
  last_run_bjt: string;
}

export interface HealthResponse {
  generated_at_bjt: string;
  sources: SourceHealth[];
}

export interface ReminderPolicy {
  remind_abstract_30d: boolean;
  remind_full_30d: boolean;
  remind_7d_sprint: boolean;
  remind_deadline_change: boolean;
}

export interface CustomVenueForm {
  id?: string;
  name: string;
  full_name: string;
  url: string;
  category: CategoryType;
  sub_fields: string[];
  rank_label: string;
  track: string;
  abstract_deadline_bjt: string;
  full_deadline_bjt: string;
  is_rolling: boolean;
  conference_date: string;
  place: string;
  comment: string;
  auto_parse: boolean;
  subscribed: boolean;
}

export interface UrlPreviewResult {
  url: string;
  page_title?: string;
  abstract_deadline_bjt?: string | null;
  full_deadline_bjt?: string | null;
  detected_timezone?: string;
  confidence: string;
  note: string;
}

export const CATEGORY_LABELS: Record<CategoryType, string> = {
  intl_conf: "国际学术会议",
  intl_journal_si: "国际期刊专刊",
  intl_journal_rolling: "常年征稿期刊",
  domestic_cn: "国内会议与期刊",
  industry_testing: "软件测试大会",
};
