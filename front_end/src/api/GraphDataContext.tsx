/**
 * Holds the knowledge graph the back-end returned, and makes it available to
 * every page.
 *
 * `KnowledgeGraph` reads from here; the Upload page writes to it (via
 * `applyGraph`) the moment a commit comes back, so the new notes are on screen
 * without a refetch.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { backend } from './backend';
import { EMPTY_VIEW_GRAPH, toViewGraph, type ViewGraph } from './graphModel';
import type { ApiGraph } from './types';

export type NodePositions = Record<string, { x: number; y: number }>;

interface GraphDataValue {
  /** Raw payload exactly as the back-end sent it (`null` until first load). */
  graph: ApiGraph | null;
  /** Render-ready graph: colours resolved, radii and coordinates computed. */
  view: ViewGraph;
  loading: boolean;
  error: string | null;
  /** Re-fetch `GET /graph`. */
  refresh: () => Promise<void>;
  /** Replace the graph with one the server just handed back (e.g. on commit). */
  applyGraph: (graph: ApiGraph) => void;
  /** Node ids added by the most recent commit, for the "NEW" highlight. */
  newNoteIds: string[];
  markNewNotes: (ids: string[]) => void;
  /**
   * Where the user has dragged nodes, overriding the computed layout.
   *
   * Held here rather than in the graph page because that page unmounts every
   * time a note is opened — keeping it local would throw the arrangement away
   * on the way to a note and back.
   */
  positions: NodePositions;
  setPositions: React.Dispatch<React.SetStateAction<NodePositions>>;
}

const GraphDataContext = createContext<GraphDataValue | null>(null);

export function GraphDataProvider({ children }: { children: ReactNode }) {
  const [graph, setGraph] = useState<ApiGraph | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [newNoteIds, setNewNoteIds] = useState<string[]>([]);
  const [positions, setPositions] = useState<NodePositions>({});
  const mounted = useRef(true);

  // A new payload is a new layout, so hand-placed positions no longer apply.
  useEffect(() => { setPositions({}); }, [graph]);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const next = await backend.fetchGraph();
      if (!mounted.current) return;
      setGraph(next);
      setError(null);
    } catch (err) {
      if (!mounted.current) return;
      setError(err instanceof Error ? err.message : 'Failed to load the knowledge graph');
    } finally {
      if (mounted.current) setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const applyGraph = useCallback((next: ApiGraph) => {
    setGraph(next);
    setError(null);
    setLoading(false);
  }, []);

  // Recomputing the layout is the expensive part — only redo it when the
  // payload identity changes.
  const view = useMemo(() => (graph ? toViewGraph(graph) : EMPTY_VIEW_GRAPH), [graph]);

  const value = useMemo<GraphDataValue>(
    () => ({
      graph, view, loading, error, refresh, applyGraph,
      newNoteIds, markNewNotes: setNewNoteIds,
      positions, setPositions,
    }),
    [graph, view, loading, error, refresh, applyGraph, newNoteIds, positions],
  );

  return <GraphDataContext.Provider value={value}>{children}</GraphDataContext.Provider>;
}

export function useGraphData(): GraphDataValue {
  const ctx = useContext(GraphDataContext);
  if (!ctx) throw new Error('useGraphData must be used inside <GraphDataProvider>');
  return ctx;
}
