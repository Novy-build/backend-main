import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { resolveChartData, resolveCollectionChartData, resolveCollectionListItems } from './chartData';
import { ChartGraphic } from './ChartGraphic';
import type { ChartLayoutNode, ChartProps, RuntimeRecord } from './types';

const BASE_PROPS: ChartProps = {
  title: 'Revenue',
  chartType: 'bar',
  dataSource: {
    kind: 'static',
    categories: ['Jan', 'Feb'],
    series: [{ id: 'actual', label: 'Actual', values: [10, 20] }],
  },
  showLegend: true,
  showGrid: true,
  showValues: false,
  emptyText: 'No chart data yet',
  palette: ['#4f46e5'],
};

function node(props: ChartProps): ChartLayoutNode {
  return {
    id: 'chart_node',
    type: 'chart',
    x: 0,
    y: 0,
    w: 360,
    h: 260,
    props,
  };
}

function record(id: string, month: string, total: number): RuntimeRecord {
  return {
    id,
    projectId: 'project',
    collectionId: 'sales',
    values: { month, total },
    createdAt: '2026-01-01T00:00:00Z',
    updatedAt: '2026-01-01T00:00:00Z',
  };
}

describe('generated chart data', () => {
  it('resolves static series with palette colors', () => {
    expect(resolveChartData(BASE_PROPS)).toEqual({
      categories: ['Jan', 'Feb'],
      series: [{ id: 'actual', label: 'Actual', color: '#4f46e5', values: [10, 20] }],
    });
  });

  it('resolves collection records and coerces non-numeric values to zero', () => {
    const records = [record('one', 'Jan', 42), record('two', '', Number.NaN)];

    expect(resolveCollectionChartData({
      type: 'load-chart-data',
      targetNodeId: 'chart_node',
      collectionId: 'sales',
      categoryFieldId: 'month',
      series: [{ id: 'total', label: 'Total', valueFieldId: 'total' }],
    }, records)).toEqual({
      kind: 'static',
      categories: ['Jan', 'Item 2'],
      series: [{ id: 'total', label: 'Total', values: [42, 0] }],
    });
  });

  it('renders an accessible SVG and a configured empty state', () => {
    const chart = renderToStaticMarkup(createElement(ChartGraphic, { node: node(BASE_PROPS), width: 360, height: 260 }));
    expect(chart).toContain('role="img"');
    expect(chart).toContain('bar chart with 2 categories and 1 series');
    expect(chart).toContain('<rect');

    const empty = renderToStaticMarkup(createElement(ChartGraphic, {
      node: node({ ...BASE_PROPS, emptyText: 'Nothing to plot', dataSource: { kind: 'static', categories: [], series: [] } }),
      width: 180,
      height: 120,
    }));
    expect(empty).toContain('Nothing to plot');
    expect(empty).not.toContain('role="img"');
  });

  it('reflows chart content for compact and wide widget sizes', () => {
    const compact = renderToStaticMarkup(createElement(ChartGraphic, { node: node(BASE_PROPS), width: 180, height: 120 }));
    const wide = renderToStaticMarkup(createElement(ChartGraphic, { node: node(BASE_PROPS), width: 720, height: 320 }));

    expect(compact).toContain('viewBox="0 0 180 120"');
    expect(compact).not.toContain('>Actual<');
    expect(wide).toContain('viewBox="0 0 720 320"');
    expect(wide).toContain('>Actual<');
  });

  it('aliases the first stored value when all fields are loaded', () => {
    expect(resolveCollectionListItems({
      type: 'load-list-items',
      targetNodeId: 'list_sales',
      collectionId: 'sales',
      fields: [],
    }, [record('one', 'Jan', 42)])).toEqual([
      { itemId: 'one', values: { month: 'Jan', total: 42, value: 'Jan' } },
    ]);
  });

  it('resolves collection records into bounded ListView items', () => {
    const records = [record('one', 'Jan', 42), record('two', 'Feb', 10)];
    expect(resolveCollectionListItems({
      type: 'load-list-items',
      targetNodeId: 'list_sales',
      collectionId: 'sales',
      fields: [{ id: 'month', label: 'Month', type: 'text' }],
      searchFieldId: 'month',
      sortFieldId: 'month',
      sortDirection: 'desc',
    }, records, 'feb')).toEqual([
      { itemId: 'two', values: { month: 'Feb', value: 'Feb' } },
    ]);
  });
});
