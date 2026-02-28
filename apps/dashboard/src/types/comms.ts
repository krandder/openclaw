import type { CommsData } from "@/api/dashboard";

export type CommsTab = "direct" | "groups" | "allowlist" | "pairings";

export interface CommsTabOption {
  key: CommsTab;
  label: string;
}

export type CommsContact = CommsData["dms"][number];
export type CommsGroupChat = CommsData["groups"][number];
export type CommsPendingRequest = CommsData["pendingPairings"][number];

export interface AllowlistRow {
  id: string;
  name: string;
  username: string | null;
  status: "Active" | "Inactive";
}
