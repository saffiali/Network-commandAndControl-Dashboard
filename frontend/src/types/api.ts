export interface AuthStatusResponse {
  setup_required: boolean;
  authenticated: boolean;
  pihole_base_url: string;
  pihole_configured: boolean;
  demo_mode?: boolean;
}

export interface NetworkDevice {
  device_key: string;
  client_identifier: string;
  is_configured_client: boolean;
  display_name: string;
  hostname: string | null;
  primary_ip: string | null;
  active_ips?: string[];
  all_ips: string[];
  mac_address: string | null;
  vendor: string | null;
  interface: string | null;
  profile_tag: string;
  device_type: string;
  owner_name: string;
  notes: string;
  online_status: "active" | "idle" | "offline";
  access_state: "blocked" | "paused" | "restricted" | "unrestricted";
  internet_blocked: boolean;
  paused_until: number | null;
  pause_reason: string;
  dns_bypass_suspected?: boolean;
  blocked_services: string[];
  effective_blocked_services?: string[];
  group_ids: number[];
  first_seen: number | null;
  last_query: number | null;
  total_queries_all_time: number;
  queries_24h: number;
  blocked_24h: number;
  allowed_24h: number;
  block_rate_24h: number;
  top_services: string[];
  top_category: string | null;
}

export interface CategoryBreakdown {
  category: string;
  queries: number;
  allowed: number;
  blocked: number;
  percentage: number;
}

export interface TimelineBucket {
  timestamp: number;
  label?: string;
  hour_label?: string;
  total: number;
  allowed: number;
  blocked: number;
}

export interface OverviewResponse {
  pihole: {
    connected: boolean;
    demo_mode?: boolean;
    base_url: string;
    blocking: string;
    timer: number | null;
  };
  kpis: {
    total_devices: number;
    active_devices: number;
    blocked_or_paused_devices: number;
    restricted_devices: number;
    queries_24h: number;
    blocked_queries_24h: number;
    percent_blocked: number;
    unique_domains: number;
    queries_per_second: number;
  };
  timeline: TimelineBucket[];
  categories: CategoryBreakdown[];
  devices_highlight: NetworkDevice[];
  global_blocked_services: string[];
}

export interface ServiceControlState {
  id: string;
  name: string;
  category: string;
  description: string;
  domains?: string[];
  group_name?: string;
  recommended_for_kids: boolean;
  blocked_on_device?: boolean;
  blocked_globally?: boolean;
  effective_blocked?: boolean;
}

export interface DomainRollupItem {
  root_domain: string;
  sample_fqdn: string;
  service_id: string | null;
  service_name: string | null;
  category: string;
  count: number;
  last_seen: number;
}

export interface ServiceUsageItem {
  service_id: string | null;
  service_name: string;
  category: string;
  queries: number;
  allowed: number;
  blocked: number;
  last_seen: number;
  is_blocked_policy: boolean;
}

export interface QueryRecord {
  id: number | null;
  timestamp: number;
  domain: string;
  root_domain: string;
  query_type: string;
  status: string;
  is_blocked: boolean;
  service_id: string | null;
  service_name: string | null;
  category: string;
  client_ip?: string;
  client_hostname?: string | null;
  device_key?: string;
  device_name?: string;
  profile_tag?: string;
  reply_type?: string | null;
  reply_ms?: number;
}

export interface DeviceInsightsResponse {
  device: NetworkDevice;
  summary: {
    total_queries: number;
    allowed_queries: number;
    blocked_queries: number;
    block_rate: number;
    unique_websites_visited: number;
    unique_blocked_domains: number;
    active_hours_24h: number;
    late_night_queries: number;
  };
  hourly_timeline: TimelineBucket[];
  categories: CategoryBreakdown[];
  services_used: ServiceUsageItem[];
  top_visited_domains: DomainRollupItem[];
  top_blocked_domains: DomainRollupItem[];
  recent_queries: QueryRecord[];
  service_controls: ServiceControlState[];
}

export interface CustomDomainRule {
  id: number | null;
  domain: string;
  display_domain: string;
  action: "deny" | "allow";
  kind: "exact" | "regex";
  enabled: boolean;
  comment: string;
  groups: number[];
  scope_label: string;
  category: string;
  date_added: number | null;
}

export interface WhitelistConflict {
  id: number | null;
  domain: string;
  kind: "exact" | "regex";
  service_id: string;
  service_name: string;
}

export interface PolicyMatrixResponse {
  services: ServiceControlState[];
  global_blocked_services: string[];
  devices: NetworkDevice[];
  custom_rules: CustomDomainRule[];
  whitelist_conflicts?: WhitelistConflict[];
}

export interface PiHoleSettingsStatus {
  base_url: string;
  has_password?: boolean;
  demo_mode?: boolean;
  connected: boolean;
  latency_ms?: number;
  blocking?: string;
  version?: Record<string, unknown>;
  error?: string | null;
}
