import type { ChartDataSource, ChartProps, DataValue, ListItemContext, RuntimeActionPayload, RuntimeRecord } from './types';

export const DEFAULT_CHART_PALETTE: readonly string[] = [
  '#4f46e5',
  '#0ea5e9',
  '#10b981',
  '#f59e0b',
  '#ef4444',
  '#8b5cf6',
];

export interface ResolvedSeries {
  id: string;
  label: string;
  color: string;
  values: number[];
}

export interface ResolvedChartData {
  categories: string[];
  series: ResolvedSeries[];
}

function numericValue(value: DataValue | undefined): number {
  if (typeof value === 'number') return Number.isFinite(value) ? value : 0;
  if (typeof value === 'string' && value.trim().length > 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  return 0;
}

/** Resolves static series or cached collection records into render-ready data. */
export function resolveChartData(
  props: ChartProps,
  override?: ChartDataSource,
): ResolvedChartData {
  const palette = props.palette.length > 0 ? props.palette : DEFAULT_CHART_PALETTE;
  const source = override ?? props.dataSource;
  return {
    categories: source.categories,
    series: source.series.map((series, index) => ({
      id: series.id,
      label: series.label,
      color: series.color ?? palette[index % palette.length] ?? '#4f46e5',
      values: series.values,
    })),
  };
}

export function resolveCollectionChartData(
  payload: RuntimeActionPayload,
  records: readonly RuntimeRecord[],
): ChartDataSource {
  const categoryFieldId = typeof payload.categoryFieldId === 'string' ? payload.categoryFieldId : '';
  const configuredSeries = Array.isArray(payload.series) ? payload.series : [];
  return {
    kind: 'static',
    categories: records.map((record, index) => {
      const value = record.values[categoryFieldId];
      const label = typeof value === 'string' ? value.trim() : String(value ?? '');
      return label || `Item ${index + 1}`;
    }),
    series: configuredSeries.map((series) => ({
      id: series.id,
      label: series.label,
      ...(series.color ? { color: series.color } : {}),
      values: records.map((record) => numericValue(record.values[series.valueFieldId])),
    })),
  };
}

export function resolveCollectionListItems(
  payload: RuntimeActionPayload,
  records: readonly RuntimeRecord[],
  searchQuery = '',
): ListItemContext[] {
  const fields = Array.isArray(payload.fields) ? payload.fields : [];
  const searchFieldId = typeof payload.searchFieldId === 'string' ? payload.searchFieldId : '';
  const sortFieldId = typeof payload.sortFieldId === 'string' ? payload.sortFieldId : '';
  let filtered = [...records];
  const query = searchQuery.trim().toLowerCase();
  if (query && searchFieldId) {
    filtered = filtered.filter((record) => String(record.values[searchFieldId] ?? '').toLowerCase().includes(query));
  }
  if (sortFieldId) {
    const direction = payload.sortDirection === 'desc' ? -1 : 1;
    filtered.sort((left, right) => direction * String(left.values[sortFieldId] ?? '')
      .localeCompare(String(right.values[sortFieldId] ?? '')));
  }
  return filtered.map((record) => {
    const values: Record<string, DataValue> = fields.length === 0
      ? { ...record.values }
      : Object.fromEntries(fields
          .filter((field) => record.values[field.id] !== undefined)
          .map((field) => [field.id, record.values[field.id]]));
    if (values.value === undefined) {
      // Empty field list means "load every field"; alias the first stored
      // value so item bindings and fallbacks can still read `value`.
      const aliasFieldId = fields[0]?.id ?? Object.keys(record.values)[0];
      if (aliasFieldId) values.value = record.values[aliasFieldId] ?? '';
    }
    return { itemId: record.id, values };
  });
}
