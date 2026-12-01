import { describe, expect, it, vi } from 'vitest';
import { executeBehavior, type LogicRuntime } from './logic';
import type { RuntimeProject } from './types';

function runtime(): LogicRuntime {
  return {
    componentValue: () => 'yes',
    componentText: () => '',
    variable: () => '',
    conversationId: () => 'conversation_test',
    sessionValue: () => '',
    setVariable: vi.fn(),
    setTheme: vi.fn(),
    setComponentValue: vi.fn(),
    changeText: vi.fn(),
    showMessage: vi.fn(),
    actionError: vi.fn(),
    navigate: vi.fn(),
    addLocalItem: vi.fn(),
    setLocalItems: vi.fn(),
    refreshCollection: vi.fn().mockResolvedValue(undefined),
    loadChartData: vi.fn().mockResolvedValue({ kind: 'static', categories: [], series: [] }),
    loadListItems: vi.fn().mockResolvedValue([]),
    executeServer: vi.fn().mockResolvedValue({ record: { id: 'record_1' } }),
  };
}

const project: RuntimeProject = {
  schemaVersion: 13,
  id: 'project_test',
  name: 'Test',
  createdAt: '2026-11-11T00:00:00Z',
  updatedAt: '2026-11-11T00:00:00Z',
  screens: [{
    id: 'screen_home',
    name: 'Home',
    path: '/',
    nodes: [],
    behaviors: [{
      id: 'behavior_click', name: 'Click', event: 'click', graphId: 'graph_click', targetNodeId: 'button_save',
    }],
    logicGraphs: [{
      id: 'graph_click',
      name: 'Click',
      sourceNodeId: 'button_save',
      nodes: [
        { kind: 'trigger', id: 'trigger', event: 'click' },
        {
          kind: 'condition', id: 'condition',
          left: { source: 'component', nodeId: 'input_ready', property: 'value' },
          operator: 'equals', compareValue: 'yes',
        },
        {
          kind: 'action', id: 'insert', payload: { type: 'insert-record', collectionId: 'notes', values: {} },
          inputMappings: { title: { source: 'literal', value: 'New note' } },
        },
        { kind: 'action', id: 'success', payload: { type: 'show-message', message: 'Saved' } },
        { kind: 'action', id: 'false_message', payload: { type: 'show-message', message: 'Skipped' } },
      ],
      edges: [
        { fromNodeId: 'trigger', fromPort: 'next', toNodeId: 'condition', toPort: 'in' },
        { fromNodeId: 'condition', fromPort: 'true', toNodeId: 'insert', toPort: 'in' },
        { fromNodeId: 'condition', fromPort: 'false', toNodeId: 'false_message', toPort: 'in' },
        { fromNodeId: 'insert', fromPort: 'success', toNodeId: 'success', toPort: 'in' },
      ],
    }],
  }],
};

describe('generated logic runtime', () => {
  it.each(['light', 'dark', 'system', 'toggle'] as const)('executes Set Theme %s locally without calling a server action', async (theme) => {
    const adapter = runtime();
    const themeProject = structuredClone(project);
    const graph = themeProject.screens[0]!.logicGraphs[0]!;
    graph.nodes = [
      { kind: 'trigger', id: 'trigger', event: 'click' },
      { kind: 'action', id: 'theme', payload: { type: 'set-theme', theme } },
    ];
    graph.edges = [{ fromNodeId: 'trigger', fromPort: 'next', toNodeId: 'theme', toPort: 'in' }];

    await executeBehavior(themeProject, 'screen_home', 'button_save', 'click', undefined, adapter);

    expect(adapter.setTheme).toHaveBeenCalledWith(theme);
    expect(adapter.executeServer).not.toHaveBeenCalled();
  });

  it('branches, executes declared server actions, and follows success edges', async () => {
    const adapter = runtime();

    await executeBehavior(project, 'screen_home', 'button_save', 'click', undefined, adapter);

    expect(adapter.executeServer).toHaveBeenCalledWith(
      'insert',
      expect.objectContaining({ type: 'insert-record', values: { title: 'New note' } }),
      { title: 'New note' },
    );
    expect(adapter.showMessage).toHaveBeenCalledWith('Saved');
    expect(adapter.showMessage).not.toHaveBeenCalledWith('Skipped');
  });

  it('follows the error edge without applying a success effect', async () => {
    const adapter = runtime();
    adapter.executeServer = vi.fn().mockRejectedValue(new Error('Write failed'));
    const failingProject = structuredClone(project);
    const graph = failingProject.screens[0]!.logicGraphs[0]!;
    graph.nodes.push({ kind: 'action', id: 'error', payload: { type: 'show-message', message: 'Try again' } });
    graph.edges.push({ fromNodeId: 'insert', fromPort: 'error', toNodeId: 'error', toPort: 'in' });

    await executeBehavior(failingProject, 'screen_home', 'button_save', 'click', undefined, adapter);

    expect(adapter.showMessage).toHaveBeenCalledWith('Write failed');
    expect(adapter.actionError).toHaveBeenCalledWith(expect.objectContaining({ message: 'Write failed' }));
    expect(adapter.showMessage).toHaveBeenCalledWith('Try again');
    expect(adapter.showMessage).not.toHaveBeenCalledWith('Saved');
  });

  it('never sends the previous node output to a non-RAG action', async () => {
    const adapter = runtime();

    await executeBehavior(project, 'screen_home', 'button_save', 'click', undefined, adapter);

    const [, , inputs] = (adapter.executeServer as ReturnType<typeof vi.fn>).mock.calls[0]!;
    expect(inputs).not.toHaveProperty('$previous');
  });

  it('sends the previous node output to a RAG action', async () => {
    const adapter = runtime();
    const ragProject = structuredClone(project);
    const graph = ragProject.screens[0]!.logicGraphs[0]!;
    graph.nodes.push(
      {
        kind: 'action',
        id: 'load',
        payload: {
          type: 'document-load',
          source: 'inline',
          sourceReference: '',
          documentId: 'doc_1',
          title: '',
          text: 'Alpha',
          metadata: {},
        },
      },
      {
        kind: 'action',
        id: 'split',
        payload: { type: 'text-split', strategy: 'recursive-character', chunkSize: 700, chunkOverlap: 100, separators: [] },
      },
    );
    graph.edges.push({ fromNodeId: 'insert', fromPort: 'success', toNodeId: 'load', toPort: 'in' });
    graph.edges.push({ fromNodeId: 'load', fromPort: 'success', toNodeId: 'split', toPort: 'in' });
    graph.edges = graph.edges.filter(
      (edge) => !(edge.fromNodeId === 'insert' && edge.fromPort === 'success' && edge.toNodeId === 'success'),
    );

    await executeBehavior(ragProject, 'screen_home', 'button_save', 'click', undefined, adapter);

    const call = (adapter.executeServer as ReturnType<typeof vi.fn>).mock.calls
      .find(([actionId]) => actionId === 'split');
    expect(call?.[2]).toHaveProperty('$previous');
  });

  it('runs chat input and chat output in the browser', async () => {
    const adapter = runtime();
    const chatProject = structuredClone(project);
    const graph = chatProject.screens[0]!.logicGraphs[0]!;
    graph.nodes.push(
      {
        kind: 'action',
        id: 'chat_input',
        payload: { type: 'chat-input', componentId: 'input_question', staticQuestion: '' },
      },
      {
        kind: 'action',
        id: 'chat_output',
        payload: { type: 'chat-output', targetNodeId: 'text_answer', citationsNodeId: 'list_citations' },
        inputMappings: {
          answer: { source: 'node-output', nodeId: 'chat_input', path: 'question' },
          citations: { source: 'literal', value: '[]' },
        },
      },
    );
    graph.edges.push({ fromNodeId: 'insert', fromPort: 'success', toNodeId: 'chat_input', toPort: 'in' });
    graph.edges.push({ fromNodeId: 'chat_input', fromPort: 'next', toNodeId: 'chat_output', toPort: 'in' });
    graph.edges = graph.edges.filter(
      (edge) => !(edge.fromNodeId === 'insert' && edge.fromPort === 'success' && edge.toNodeId === 'success'),
    );

    await executeBehavior(chatProject, 'screen_home', 'button_save', 'click', undefined, adapter);

    expect(adapter.changeText).toHaveBeenCalledWith('text_answer', 'yes');
    expect(adapter.setLocalItems).toHaveBeenCalled();
    expect(
      (adapter.executeServer as ReturnType<typeof vi.fn>).mock.calls
        .some(([actionId]) => actionId === 'chat_input' || actionId === 'chat_output'),
    ).toBe(false);
  });

  it('loads chart data through the browser Logic adapter', async () => {
    const adapter = runtime();
    const chartProject = structuredClone(project);
    const graph = chartProject.screens[0]!.logicGraphs[0]!;
    graph.nodes = [
      { kind: 'trigger', id: 'trigger', event: 'click' },
      { kind: 'action', id: 'load_chart', payload: {
        type: 'load-chart-data', targetNodeId: 'chart_sales', collectionId: 'sales',
        categoryFieldId: 'month', series: [{ id: 'total', label: 'Total', valueFieldId: 'total' }],
      } },
    ];
    graph.edges = [{ fromNodeId: 'trigger', fromPort: 'next', toNodeId: 'load_chart', toPort: 'in' }];

    await executeBehavior(chartProject, 'screen_home', 'button_save', 'click', undefined, adapter);

    expect(adapter.loadChartData).toHaveBeenCalledWith(
      'chart_sales',
      'sales',
      expect.objectContaining({ type: 'load-chart-data', categoryFieldId: 'month' }),
    );
    expect(adapter.executeServer).not.toHaveBeenCalled();
  });

  it('loads list items through the browser Logic adapter', async () => {
    const adapter = runtime();
    const listProject = structuredClone(project);
    const graph = listProject.screens[0]!.logicGraphs[0]!;
    graph.nodes = [
      { kind: 'trigger', id: 'trigger', event: 'click' },
      { kind: 'action', id: 'load_list', payload: {
        type: 'load-list-items', targetNodeId: 'list_notes', collectionId: 'notes',
        fields: [{ id: 'title', label: 'Title', type: 'text' }],
      } },
    ];
    graph.edges = [{ fromNodeId: 'trigger', fromPort: 'next', toNodeId: 'load_list', toPort: 'in' }];

    await executeBehavior(listProject, 'screen_home', 'button_save', 'click', undefined, adapter);

    expect(adapter.loadListItems).toHaveBeenCalledWith(
      'list_notes',
      'notes',
      expect.objectContaining({ type: 'load-list-items' }),
    );
    expect(adapter.executeServer).not.toHaveBeenCalled();
  });
});
