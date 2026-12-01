import type {
  ChartDataSource,
  DataValue,
  ListItemContext,
  RuntimeActionPayload,
  RuntimeEvent,
  RuntimeLogicNode,
  RuntimeJsonValue,
  RuntimePort,
  RuntimeProject,
  ValueExpression,
} from './types';

const MAX_STEPS = 100;
const SERVER_ACTIONS = new Set([
  'get-records', 'get-record', 'insert-record', 'update-record', 'delete-record', 'send-email',
]);
/** Server-side RAG actions accept the previous node output as `$previous`. */
const RAG_ACTIONS = new Set([
  'document-load', 'document-upload', 'text-split', 'embedding-generate', 'vector-store',
  'rerank', 'prompt-template', 'memory', 'ai-agent',
]);

export interface LogicRuntime {
  componentValue(nodeId: string): string;
  componentText(nodeId: string): string;
  variable(name: string): string;
  conversationId(): string;
  sessionValue(path: 'user.email' | 'user.name' | 'user.id'): string;
  setVariable(name: string, value: string): void;
  setTheme(theme: 'light' | 'dark' | 'system' | 'toggle'): void;
  setComponentValue(nodeId: string, value: string): void;
  changeText(nodeId: string, text: string): void;
  showMessage(message: string): void;
  actionError?(error: unknown): void;
  navigate(screenId: string, recordContext?: { collectionId: string; recordId: string }): void;
  addLocalItem(
    listViewId: string,
    placement: 'append' | 'prepend',
    values: Readonly<Record<string, DataValue>>,
  ): void;
  setLocalItems(
    listViewId: string,
    items: ReadonlyArray<{ itemId: string; values: Readonly<Record<string, DataValue>> }>,
  ): void;
  refreshCollection(collectionId: string): Promise<void>;
  loadChartData(nodeId: string, collectionId: string, payload: RuntimeActionPayload): Promise<ChartDataSource>;
  loadListItems(
    nodeId: string,
    collectionId: string,
    payload: RuntimeActionPayload,
  ): Promise<ReadonlyArray<{ itemId: string; values: Readonly<Record<string, DataValue>> }>>;
  executeServer(
    actionId: string,
    payload: RuntimeActionPayload,
    inputs: Readonly<Record<string, RuntimeJsonValue>>,
  ): Promise<Record<string, unknown>>;
}

export async function executeBehavior(
  project: RuntimeProject,
  screenId: string,
  sourceNodeId: string,
  event: RuntimeEvent,
  item: ListItemContext | undefined,
  runtime: LogicRuntime,
): Promise<void> {
  const screen = project.screens.find((candidate) => candidate.id === screenId);
  const behavior = screen?.behaviors.find(
    (candidate) => candidate.targetNodeId === sourceNodeId && candidate.event === event,
  );
  const graph = behavior
    ? screen?.logicGraphs.find((candidate) => candidate.id === behavior.graphId)
    : undefined;
  const trigger = graph?.nodes.find((node) => node.kind === 'trigger');
  if (!screen || !graph || !trigger) return;

  const nodes = new Map(graph.nodes.map((node) => [node.id, node]));
  const outputs = new Map<string, unknown>();
  let currentId: string | undefined = trigger.id;
  let steps = 0;
  while (currentId && steps < MAX_STEPS) {
    steps += 1;
    const node = nodes.get(currentId);
    if (!node) break;
    let output: RuntimePort = 'next';
    if (node.kind === 'condition') {
      output = evaluate(node, item, outputs, runtime) ? 'true' : 'false';
    } else if (node.kind === 'action') {
      try {
        const mappedInputs = resolveInputs(node.inputMappings, item, outputs, runtime);
        const previousEdge = graph.edges.find(
          (edge) => edge.kind !== 'resource' && edge.toNodeId === node.id &&
            (edge.toPort ?? 'in') === 'in',
        );
        const previousOutput = previousEdge ? outputs.get(previousEdge.fromNodeId) : undefined;
        const inputs = previousOutput === undefined || !RAG_ACTIONS.has(node.payload.type)
          ? mappedInputs
          : { ...mappedInputs, $previous: runtimeValue(previousOutput) };
        const result = await executeAction(project, node, inputs, runtime);
        outputs.set(node.id, result);
        output = isAsyncAction(node.payload.type) ? 'success' : 'next';
      } catch (error: unknown) {
        const message = error instanceof Error ? error.message : 'The action could not be completed.';
        outputs.set(node.id, { error: message });
        runtime.actionError?.(error);
        runtime.showMessage(message);
        output = 'error';
      }
    }
    currentId = graph.edges.find(
      (edge) => edge.kind !== 'resource' && edge.fromNodeId === node.id &&
        (edge.fromPort ?? 'next') === output && (edge.toPort ?? 'in') === 'in',
    )?.toNodeId;
  }
}

async function executeAction(
  project: RuntimeProject,
  node: Extract<RuntimeLogicNode, { kind: 'action' }>,
  inputs: Readonly<Record<string, RuntimeJsonValue>>,
  runtime: LogicRuntime,
): Promise<Record<string, unknown>> {
  const payload = mappedPayload(node.payload, inputs);
  switch (payload.type) {
    case 'change-text':
      runtime.changeText(text(payload.targetNodeId), text(payload.text));
      return { text: text(payload.text) };
    case 'show-message':
      runtime.showMessage(text(payload.message));
      return { message: text(payload.message) };
    case 'navigate': {
      const target = project.screens.find((candidate) => candidate.id === payload.targetScreenId);
      if (!target) throw new Error('The destination screen is unavailable.');
      runtime.navigate(text(payload.targetScreenId), payload.recordContext);
      return { screenId: payload.targetScreenId };
    }
    case 'set-variable':
      runtime.setVariable(text(payload.name), text(payload.value));
      return { name: payload.name, value: payload.value };
    case 'set-theme': {
      const next = node.payload.theme;
      if (next !== 'light' && next !== 'dark' && next !== 'system' && next !== 'toggle') {
        throw new Error('The app theme mode is invalid.');
      }
      runtime.setTheme(next);
      return { theme: next };
    }
    case 'set-component-value':
      runtime.setComponentValue(text(payload.targetNodeId), text(payload.value));
      return { nodeId: payload.targetNodeId, value: payload.value };
    case 'add-local-list-item':
      runtime.addLocalItem(
        text(payload.targetNodeId),
        payload.placement === 'prepend' ? 'prepend' : 'append',
        payload.values ?? {},
      );
      return { values: payload.values ?? {} };
    case 'chat-input': {
      const componentId = text(payload.componentId);
      const question = text(inputs.question) ||
        (componentId ? runtime.componentValue(componentId) : '') ||
        text(payload.staticQuestion);
      return { question, conversationId: text(inputs.conversationId) || runtime.conversationId() };
    }
    case 'chat-output': {
      const answer = text(inputs.answer);
      const targetNodeId = text(payload.targetNodeId);
      if (targetNodeId) runtime.changeText(targetNodeId, answer);
      const citationsNodeId = text(payload.citationsNodeId);
      if (citationsNodeId) {
        const citations = Array.isArray(inputs.citations) ? inputs.citations : [];
        runtime.setLocalItems(citationsNodeId, citations.map((candidate, index) => {
          const citation = isRecord(candidate) ? candidate : {};
          return {
            itemId: text(citation.reference) || `citation_${index + 1}`,
            values: {
              reference: text(citation.reference),
              documentId: text(citation.documentId),
              title: text(citation.title),
              snippet: text(citation.snippet),
              score: typeof citation.score === 'number' ? citation.score : 0,
            },
          };
        }));
      }
      return { answer, citations: Array.isArray(inputs.citations) ? inputs.citations : [] };
    }
    case 'chat-message': {
      const targetNodeId = text(payload.targetNodeId);
      const messageText = text(inputs.text) || text(payload.text);
      const citationTitles = Array.isArray(inputs.citations)
        ? inputs.citations.map((candidate) => isRecord(candidate) ? text(candidate.title) : '').filter(Boolean).join(', ')
        : '';
      runtime.addLocalItem(targetNodeId, 'append', {
        role: payload.role === 'user' ? 'user' : 'assistant',
        text: messageText,
        citations: citationTitles,
      });
      return { role: payload.role, text: messageText, citations: inputs.citations ?? [] };
    }
    case 'refresh-collection':
      await runtime.refreshCollection(text(payload.collectionId));
      return { collectionId: payload.collectionId };
    case 'load-chart-data': {
      const nodeId = text(payload.targetNodeId);
      const collectionId = text(payload.collectionId);
      const dataSource = await runtime.loadChartData(nodeId, collectionId, payload);
      return { nodeId, collectionId, dataSource };
    }
    case 'load-list-items': {
      const nodeId = text(payload.targetNodeId);
      const collectionId = text(payload.collectionId);
      const items = await runtime.loadListItems(nodeId, collectionId, payload);
      return { nodeId, collectionId, items };
    }
    default:
      if (!SERVER_ACTIONS.has(payload.type)) {
        // The server returns the canonical unsupported-capability error for
        // deferred AI/RAG/CV actions. Browser-only actions are all handled above.
      }
      return runtime.executeServer(node.id, payload, inputs);
  }
}

function mappedPayload(
  payload: RuntimeActionPayload,
  inputs: Readonly<Record<string, RuntimeJsonValue>>,
): RuntimeActionPayload {
  const result: RuntimeActionPayload = { ...payload };
  for (const [key, value] of Object.entries(inputs)) {
    if (key === '$recordId') {
      result.recordId = text(value);
      if (result.recordContext) result.recordContext = { ...result.recordContext, recordId: text(value) };
    } else if (result.values && !key.startsWith('$')) {
      result.values = { ...result.values, [key]: primitiveValue(value) };
    } else {
      result[key] = value;
    }
  }
  return result;
}

function resolveInputs(
  mappings: Readonly<Record<string, ValueExpression>> | undefined,
  item: ListItemContext | undefined,
  outputs: ReadonlyMap<string, unknown>,
  runtime: LogicRuntime,
): Record<string, RuntimeJsonValue> {
  return Object.fromEntries(
    Object.entries(mappings ?? {}).map(([key, expression]) => [
      key,
      runtimeValue(resolveExpression(expression, item, outputs, runtime)),
    ]),
  );
}

function resolveExpression(
  expression: ValueExpression,
  item: ListItemContext | undefined,
  outputs: ReadonlyMap<string, unknown>,
  runtime: LogicRuntime,
): unknown {
  switch (expression.source) {
    case 'literal': return expression.value;
    case 'component': return expression.property === 'text'
      ? runtime.componentText(expression.nodeId)
      : runtime.componentValue(expression.nodeId);
    case 'list-item': return expression.fieldId === '$id'
      ? item?.itemId ?? ''
      : item?.values[expression.fieldId] ?? '';
    case 'variable': return runtime.variable(expression.name);
    case 'node-output': return readPath(outputs.get(expression.nodeId), expression.path);
    case 'session': return runtime.sessionValue(expression.path);
  }
}

function evaluate(
  condition: Extract<RuntimeLogicNode, { kind: 'condition' }>,
  item: ListItemContext | undefined,
  outputs: ReadonlyMap<string, unknown>,
  runtime: LogicRuntime,
): boolean {
  const actual = text(resolveExpression(condition.left, item, outputs, runtime));
  switch (condition.operator) {
    case 'equals': return actual === condition.compareValue;
    case 'not-equals': return actual !== condition.compareValue;
    case 'contains': return actual.includes(condition.compareValue);
    case 'not-contains': return !actual.includes(condition.compareValue);
    case 'is-empty': return actual.length === 0;
    case 'is-not-empty': return actual.length > 0;
  }
}

function isAsyncAction(type: string): boolean {
  return SERVER_ACTIONS.has(type) || type === 'refresh-collection' || type === 'load-chart-data' || type === 'load-list-items' ||
    type.startsWith('rag-') || type.startsWith('vector-') || type.startsWith('cv-') ||
    ['document-load', 'document-upload', 'embedding-generate', 'query-embedding',
      'rerank', 'llm-generate', 'memory', 'chat-model',
      'ai-agent'].includes(type);
}

function readPath(value: unknown, path: string): unknown {
  let current = value;
  for (const segment of path.split('.').filter(Boolean)) {
    if (!isRecord(current) || !(segment in current)) return '';
    current = current[segment];
  }
  return current ?? '';
}

function runtimeValue(value: unknown): RuntimeJsonValue {
  return typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean' || value === null
    ? value
    : Array.isArray(value)
      ? value.map(runtimeValue)
      : isRecord(value)
        ? Object.fromEntries(Object.entries(value).map(([key, item]) => [key, runtimeValue(item)]))
        : text(value);
}

/** Record fields accept primitive values only, so structured inputs are flattened. */
function primitiveValue(value: RuntimeJsonValue): DataValue {
  return typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean' || value === null
    ? value
    : text(value);
}

function text(value: unknown): string {
  return value === null || value === undefined ? '' : String(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
