import { ChartGraphic } from './ChartGraphic';
import { useRuntime } from './RuntimeProvider';
import type { ChartLayoutNode } from './types';

/**
 * Browser-only chart renderer. Collection records reach it only through a
 * Load Chart Data Logic action; the component itself has no database binding.
 */
export function ChartView({ node, width, height }: { node: ChartLayoutNode; width: number; height: number }) {
  const runtime = useRuntime();
  return <ChartGraphic dataSource={runtime.chartDataByNode[node.id]} height={height} node={node} width={width} />;
}
