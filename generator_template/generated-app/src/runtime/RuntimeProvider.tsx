import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from 'react';
import { useNavigate } from 'react-router';
import { layout } from '../generated/layout';
import { project } from '../generated/project';
import {
  executeRuntimeAction,
  executeDocumentUploadAction,
  executeVisionAction,
  getRuntimeSession,
  listRuntimeRecords,
  logoutRuntimeSession,
  RuntimeApiError,
  type RuntimeUser,
} from './client';
import { executeBehavior, type LogicRuntime } from './logic';
import { resolveCollectionChartData, resolveCollectionListItems } from './chartData';
import type {
  ChartDataSource,
  ListItemContext,
  RuntimeActionPayload,
  RuntimeEvent,
  RuntimeRecord,
} from './types';
import { useAppTheme } from './theme';

interface RuntimeContextValue {
  componentValues: Readonly<Record<string, string>>;
  textOverrides: Readonly<Record<string, string>>;
  recordsByCollection: Readonly<Record<string, RuntimeRecord[]>>;
  chartDataByNode: Readonly<Record<string, ChartDataSource>>;
  /** Collection items loaded by Load List Items Logic actions, keyed by ListView ID. */
  listItemsByListView: Readonly<Record<string, ListItemContext[]>>;
  localItemsByListView: Readonly<Record<string, ListItemContext[]>>;
  /** Opt-in selected row per ListView, used by selected item styling. */
  selectedItemByListView: Readonly<Record<string, string>>;
  selectListItem(listViewId: string, itemId: string): void;
  pendingChatNodeIds: ReadonlySet<string>;
  toast: string | null;
  runtimeUser: RuntimeUser | null;
  authPrompt: string | null;
  hasBehavior(screenId: string, nodeId: string, event: RuntimeEvent): boolean;
  setComponentValue(nodeId: string, value: string): void;
  registerMedia(nodeId: string, media: Blob | null): void;
  trigger(screenId: string, nodeId: string, event: RuntimeEvent, item?: ListItemContext): Promise<void>;
  submitChat(screenId: string, nodeId: string, question: string): Promise<void>;
  ensureCollection(collectionId: string, force?: boolean): Promise<void>;
  loadChartData(nodeId: string, collectionId: string, payload: RuntimeActionPayload): Promise<ChartDataSource>;
  loadListItems(nodeId: string, collectionId: string, payload: RuntimeActionPayload, searchQuery?: string): Promise<ListItemContext[]>;
  loadListItems(nodeId: string, collectionId: string, payload: RuntimeActionPayload): Promise<ListItemContext[]>;
  dismissToast(): void;
  requestSignIn(reason?: string): void;
  closeAuthPrompt(): void;
  completeSignIn(user: RuntimeUser): void;
  signOut(): Promise<void>;
}

const RuntimeContext = createContext<RuntimeContextValue | null>(null);

export function RuntimeProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const { setTheme, toggleTheme } = useAppTheme();
  const [componentValues, setComponentValues] = useState<Record<string, string>>({});
  const [textOverrides, setTextOverrides] = useState<Record<string, string>>({});
  const [recordsByCollection, setRecordsByCollection] = useState<Record<string, RuntimeRecord[]>>({});
  const [chartDataByNode, setChartDataByNode] = useState<Record<string, ChartDataSource>>({});
  const [listItemsByListView, setListItemsByListView] = useState<Record<string, ListItemContext[]>>({});
  const [localItemsByListView, setLocalItemsByListView] = useState<Record<string, ListItemContext[]>>({});
  const [selectedItemByListView, setSelectedItemByListView] = useState<Record<string, string>>({});
  const [pendingChatNodeIds, setPendingChatNodeIds] = useState<ReadonlySet<string>>(() => new Set());
  const [toast, setToast] = useState<string | null>(null);
  const [runtimeUser, setRuntimeUser] = useState<RuntimeUser | null>(null);
  const [authPrompt, setAuthPrompt] = useState<string | null>(null);
  const componentValuesRef = useRef(componentValues);
  const textOverridesRef = useRef(textOverrides);
  const variablesRef = useRef(new Map<string, string>());
  const loadedCollectionsRef = useRef(new Set<string>());
  const loadingCollectionsRef = useRef(new Map<string, Promise<void>>());
  const inFlightRef = useRef(new Set<string>());
  const pendingChatNodeIdsRef = useRef(new Set<string>());
  const optimisticChatMessagesRef = useRef(new Map<string, string>());
  const mediaRef = useRef(new Map<string, Blob>());
  const conversationIdRef = useRef(`conversation_${crypto.randomUUID()}`);
  const runtimeUserRef = useRef<RuntimeUser | null>(null);

  useEffect(() => {
    void getRuntimeSession()
      .then((user) => { runtimeUserRef.current = user; setRuntimeUser(user); })
      .catch(() => { runtimeUserRef.current = null; setRuntimeUser(null); });
  }, []);

  const requestSignIn = useCallback((reason = 'Sign in to continue.'): void => {
    setAuthPrompt(reason);
  }, []);

  const closeAuthPrompt = useCallback((): void => {
    setAuthPrompt(null);
  }, []);

  const completeSignIn = useCallback((user: RuntimeUser): void => {
    runtimeUserRef.current = user;
    setRuntimeUser(user);
    setAuthPrompt(null);
  }, []);

  const signOut = useCallback(async (): Promise<void> => {
    try {
      await logoutRuntimeSession();
    } finally {
      runtimeUserRef.current = null;
      setRuntimeUser(null);
    }
  }, []);

  const updateComponentValue = useCallback((nodeId: string, value: string): void => {
    componentValuesRef.current = { ...componentValuesRef.current, [nodeId]: value };
    setComponentValues(componentValuesRef.current);
  }, []);

  const selectListItem = useCallback((listViewId: string, itemId: string): void => {
    setSelectedItemByListView((current) => ({ ...current, [listViewId]: itemId }));
  }, []);

  const appendLocalItem = useCallback((
    listViewId: string,
    placement: 'prepend' | 'append',
    values: Readonly<Record<string, import('./types').DataValue>>,
  ): void => {
    const next = { itemId: `local_${crypto.randomUUID()}`, values: { ...values } };
    setLocalItemsByListView((current) => {
      const items = current[listViewId] ?? [];
      return {
        ...current,
        [listViewId]: placement === 'prepend' ? [next, ...items] : [...items, next],
      };
    });
  }, []);

  const addRuntimeLocalItem = useCallback((
    listViewId: string,
    placement: 'prepend' | 'append',
    values: Readonly<Record<string, import('./types').DataValue>>,
  ): void => {
    if (values.role === 'user'
      && optimisticChatMessagesRef.current.get(listViewId) === values.text) {
      optimisticChatMessagesRef.current.delete(listViewId);
      return;
    }
    appendLocalItem(listViewId, placement, values);
  }, [appendLocalItem]);

  const ensureCollection = useCallback(async (collectionId: string, force = false): Promise<void> => {
    if (!collectionId) return;
    if (!force && loadedCollectionsRef.current.has(collectionId)) return;
    const active = loadingCollectionsRef.current.get(collectionId);
    if (active) return active;
    const request = listRuntimeRecords(collectionId)
      .then((records) => {
        setRecordsByCollection((current) => ({ ...current, [collectionId]: records }));
        loadedCollectionsRef.current.add(collectionId);
      })
      .catch((error: unknown) => {
        if (isAuthRequiredError(error)) {
          requestSignIn('Sign in to load this part of the app.');
        } else {
          setToast(error instanceof Error ? error.message : 'Records could not be loaded.');
        }
        throw error;
      })
      .finally(() => loadingCollectionsRef.current.delete(collectionId));
    loadingCollectionsRef.current.set(collectionId, request);
    return request;
  }, [requestSignIn]);

  const loadChartData = useCallback(async (
    nodeId: string,
    collectionId: string,
    payload: RuntimeActionPayload,
  ): Promise<ChartDataSource> => {
    if (!nodeId || !collectionId) throw new Error('Chart and collection are required.');
    const records = await listRuntimeRecords(collectionId);
    const dataSource = resolveCollectionChartData(payload, records);
    setRecordsByCollection((current) => ({ ...current, [collectionId]: records }));
    loadedCollectionsRef.current.add(collectionId);
    setChartDataByNode((current) => ({ ...current, [nodeId]: dataSource }));
    return dataSource;
  }, []);

  const loadListItems = useCallback(async (
    nodeId: string,
    collectionId: string,
    payload: RuntimeActionPayload,
    searchQuery = '',
  ): Promise<ListItemContext[]> => {
    if (!nodeId || !collectionId) throw new Error('ListView and collection are required.');
    const records = await listRuntimeRecords(collectionId);
    const items = resolveCollectionListItems(payload, records, searchQuery);
    setRecordsByCollection((current) => ({ ...current, [collectionId]: records }));
    loadedCollectionsRef.current.add(collectionId);
    setListItemsByListView((current) => ({ ...current, [nodeId]: items }));
    return items;
  }, []);

  const refreshCollection = useCallback(async (collectionId: string, force = true): Promise<void> => {
    await ensureCollection(collectionId, force);
    const loaders = project.screens
      .flatMap((screen) => screen.logicGraphs ?? [])
      .flatMap((graph) => graph.nodes)
      .flatMap((node) => node.kind === 'action'
        && node.payload.type === 'load-list-items'
        && node.payload.collectionId === collectionId
        ? [node.payload as RuntimeActionPayload]
        : []);
    await Promise.all(loaders.map((payload) =>
      loadListItems(String(payload.targetNodeId ?? ''), collectionId, payload)));
  }, [ensureCollection, loadListItems]);

  const trigger = useCallback(async (
    screenId: string,
    nodeId: string,
    event: RuntimeEvent,
    item?: ListItemContext,
  ): Promise<void> => {
    const guardKey = `${screenId}:${nodeId}:${event}`;
    if (inFlightRef.current.has(guardKey)) return;
    inFlightRef.current.add(guardKey);
    const runtime: LogicRuntime = {
      componentValue: (id) => componentValuesRef.current[id] ?? initialComponentValue(id),
      componentText: (id) => textOverridesRef.current[id] ?? findText(id),
      variable: (name) => variablesRef.current.get(name) ?? '',
      conversationId: () => conversationIdRef.current,
      sessionValue: (path) => {
        if (!runtimeUserRef.current) {
          requestSignIn('Sign in to continue.');
          throw new RuntimeApiError('runtime_auth_required', 'Sign in to continue.');
        }
        if (path === 'user.id') return runtimeUserRef.current.id;
        if (path === 'user.email') return runtimeUserRef.current.email;
        return runtimeUserRef.current.isAnonymous
          ? 'Face user'
          : runtimeUserRef.current.email.split('@')[0] ?? '';
      },
      setVariable: (name, value) => { variablesRef.current.set(name, value); },
      setTheme: (theme) => {
        if (theme === 'toggle') toggleTheme();
        else setTheme(theme);
      },
      setComponentValue: updateComponentValue,
      changeText: (id, text) => {
        textOverridesRef.current = { ...textOverridesRef.current, [id]: text };
        setTextOverrides(textOverridesRef.current);
      },
      showMessage: (message) => { if (message) setToast(message); },
      actionError: (error) => {
        if (isAuthRequiredError(error)) requestSignIn('Sign in to continue.');
      },
      navigate: (targetScreenId, recordContext) => {
        const target = layout.screens.find((screen) => screen.screenId === targetScreenId);
        if (!target) throw new Error('The destination screen is unavailable.');
        let path = target.path;
        if (recordContext) {
          for (const parameter of target.routeParameters ?? []) {
            if (parameter.collectionId === recordContext.collectionId) {
              path = path.replace(`:${parameter.name}`, encodeURIComponent(recordContext.recordId));
            }
          }
        }
        navigate(path);
      },
      addLocalItem: addRuntimeLocalItem,
      setLocalItems: (listViewId, items) => {
        setLocalItemsByListView((current) => ({
          ...current,
          [listViewId]: items.map((item) => ({
            itemId: item.itemId,
            values: { ...item.values },
          })),
        }));
      },
      refreshCollection,
      loadChartData,
      loadListItems: async (nodeId, collectionId, payload) => {
        const searchComponentId = typeof payload.searchComponentId === 'string' ? payload.searchComponentId : '';
        return loadListItems(nodeId, collectionId, payload, componentValuesRef.current[searchComponentId] ?? '');
      },
      executeServer: async (actionId, payload, inputs) => {
        const response = payload.type.startsWith('cv-')
          ? await executeVisionAction(actionId, inputs, resolveMedia(payload, inputs, mediaRef.current))
          : payload.type === 'document-upload'
            ? await executeDocumentUploadAction(actionId, inputs, resolveMedia(payload, inputs, mediaRef.current))
          : await executeRuntimeAction(actionId, inputs);
        if (payload.type === 'document-upload') {
          const nodeId = mediaNodeId(payload, inputs);
          if (nodeId) {
            mediaRef.current.delete(nodeId);
            updateComponentValue(nodeId, '');
          }
        }
        if (payload.type === 'cv-verify' && response.output.verified === true) {
          const user = await getRuntimeSession();
          runtimeUserRef.current = user;
          setRuntimeUser(user);
        }
        reconcile(payload, response.output, setRecordsByCollection);
        return response.output;
      },
    };
    try {
      await executeBehavior(project, screenId, nodeId, event, item, runtime);
    } catch (error: unknown) {
      if (isAuthRequiredError(error)) {
        requestSignIn('Sign in to continue.');
      } else {
        setToast(error instanceof Error ? error.message : 'The workflow could not be completed.');
      }
    } finally {
      inFlightRef.current.delete(guardKey);
    }
  }, [addRuntimeLocalItem, loadChartData, loadListItems, navigate, refreshCollection, requestSignIn, setTheme, toggleTheme, updateComponentValue]);

  const submitChat = useCallback(async (
    screenId: string,
    nodeId: string,
    question: string,
  ): Promise<void> => {
    const message = question.trim();
    if (!message || pendingChatNodeIdsRef.current.has(nodeId)) return;
    pendingChatNodeIdsRef.current.add(nodeId);
    optimisticChatMessagesRef.current.set(nodeId, message);
    setPendingChatNodeIds(new Set(pendingChatNodeIdsRef.current));
    appendLocalItem(nodeId, 'append', { role: 'user', text: message, citations: '' });
    updateComponentValue(nodeId, message);
    try {
      await trigger(screenId, nodeId, 'change');
    } finally {
      optimisticChatMessagesRef.current.delete(nodeId);
      pendingChatNodeIdsRef.current.delete(nodeId);
      setPendingChatNodeIds(new Set(pendingChatNodeIdsRef.current));
    }
  }, [appendLocalItem, trigger, updateComponentValue]);

  const hasBehavior = useCallback((screenId: string, nodeId: string, event: RuntimeEvent): boolean => {
    return project.screens.some((screen) => screen.id === screenId && screen.behaviors.some(
      (behavior) => behavior.targetNodeId === nodeId && behavior.event === event,
    ));
  }, []);

  const value = useMemo<RuntimeContextValue>(() => ({
    componentValues,
    textOverrides,
    recordsByCollection,
    chartDataByNode,
    listItemsByListView,
    localItemsByListView,
    selectedItemByListView,
    selectListItem,
    pendingChatNodeIds,
    toast,
    runtimeUser,
    authPrompt,
    hasBehavior,
    setComponentValue: updateComponentValue,
    trigger,
    submitChat,
    ensureCollection,
    loadChartData,
    loadListItems,
    dismissToast: () => setToast(null),
    requestSignIn,
    closeAuthPrompt,
    completeSignIn,
    signOut,
    registerMedia: (nodeId, media) => {
      if (media) {
        mediaRef.current.set(nodeId, media);
        updateComponentValue(nodeId, `media:${nodeId}`);
      } else {
        mediaRef.current.delete(nodeId);
        updateComponentValue(nodeId, '');
      }
    },
  }), [authPrompt, chartDataByNode, closeAuthPrompt, componentValues, completeSignIn, ensureCollection, hasBehavior, loadChartData, listItemsByListView, loadListItems, localItemsByListView, selectedItemByListView, selectListItem, pendingChatNodeIds, recordsByCollection, requestSignIn, runtimeUser, signOut, submitChat, textOverrides, toast, trigger, updateComponentValue]);

  return <RuntimeContext.Provider value={value}>{children}</RuntimeContext.Provider>;
}

function resolveMedia(
  payload: RuntimeActionPayload,
  inputs: Readonly<Record<string, import('./types').RuntimeJsonValue>>,
  media: ReadonlyMap<string, Blob>,
): Blob {
  const nodeId = mediaNodeId(payload, inputs);
  const captured = media.get(nodeId);
  if (!captured) throw new Error('Select or capture media before running this action.');
  return captured;
}

function mediaNodeId(
  payload: RuntimeActionPayload,
  inputs: Readonly<Record<string, import('./types').RuntimeJsonValue>>,
): string {
  const reference = typeof inputs.mediaReference === 'string'
    ? inputs.mediaReference
    : typeof payload.mediaReference === 'string' ? payload.mediaReference : '';
  return reference.startsWith('media:') ? reference.slice('media:'.length) : '';
}

export function useRuntime(): RuntimeContextValue {
  const value = useContext(RuntimeContext);
  if (!value) throw new Error('useRuntime must be used inside RuntimeProvider.');
  return value;
}

function reconcile(
  payload: RuntimeActionPayload,
  output: Readonly<Record<string, unknown>>,
  setRecords: Dispatch<SetStateAction<Record<string, RuntimeRecord[]>>>,
): void {
  const collectionId = typeof payload.collectionId === 'string' ? payload.collectionId : '';
  if (!collectionId) return;
  setRecords((current) => {
    const records = current[collectionId] ?? [];
    if (payload.type === 'get-records' && Array.isArray(output.records)) {
      return { ...current, [collectionId]: output.records.filter(isRuntimeRecord) };
    }
    const record = isRuntimeRecord(output.record) ? output.record : null;
    if (payload.type === 'insert-record' && record) return { ...current, [collectionId]: [...records, record] };
    if (payload.type === 'update-record' && record) {
      return { ...current, [collectionId]: records.map((item) => item.id === record.id ? record : item) };
    }
    if (payload.type === 'delete-record' && typeof output.deletedRecordId === 'string') {
      return { ...current, [collectionId]: records.filter((item) => item.id !== output.deletedRecordId) };
    }
    if (payload.type === 'get-record' && record) {
      return { ...current, [collectionId]: records.some((item) => item.id === record.id)
        ? records.map((item) => item.id === record.id ? record : item)
        : [...records, record] };
    }
    return current;
  });
}

function findText(nodeId: string): string {
  for (const screen of layout.screens) {
    const node = flatten(screen.nodes).find((candidate) => candidate.id === nodeId);
    if (node?.type === 'text') return node.props.text;
  }
  return '';
}

function initialComponentValue(nodeId: string): string {
  for (const screen of layout.screens) {
    const node = flatten(screen.nodes).find((candidate) => candidate.id === nodeId);
    if (!node) continue;
    if (node.type === 'checkbox' || node.type === 'switch') return String(node.props.checked);
    if (node.type === 'radio' || node.type === 'dropdown') {
      return node.props.options[node.props.selectedIndex] ?? '';
    }
    if (node.type === 'slider') return String(node.props.value);
    return '';
  }
  return '';
}

function flatten(nodes: readonly import('./types').GeneratedLayoutNode[]): import('./types').GeneratedLayoutNode[] {
  return nodes.flatMap((node) => [
    node,
    ...('children' in node ? flatten(node.children) : []),
    ...(node.type === 'listview' ? flatten(node.itemFrame.children) : []),
  ]);
}

function isRuntimeRecord(value: unknown): value is RuntimeRecord {
  return typeof value === 'object' && value !== null && !Array.isArray(value) &&
    typeof (value as Record<string, unknown>).id === 'string' &&
    typeof (value as Record<string, unknown>).collectionId === 'string';
}

function isAuthRequiredError(error: unknown): boolean {
  return error instanceof RuntimeApiError
    && (error.code === 'runtime_auth_required' || error.code === 'rag_memory_auth_required');
}
