export interface IncidentPageFilters {
  severity: string | null;
  category: string | null;
  resolved: boolean | null;
  hours: number;
  search: string;
}
