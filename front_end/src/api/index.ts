/** Public surface of the API layer. */

export * from './types';
export { backend, useMockApi, type KnowledgeBackend } from './backend';
export { API_BASE_URL, isBackendConfigured, UPLOAD_LIMITS, ENDPOINTS } from './config';
export { GraphDataProvider, useGraphData } from './GraphDataContext';
export { toViewGraph, EMPTY_VIEW_GRAPH, VIEW_W, VIEW_H } from './graphModel';
export type { ViewGraph, ViewNode, ViewEdge } from './graphModel';
export { useUploadJob, type UploadJob, type UploadPhase } from './useUploadJob';
export { useEased } from './useEased';
export * from './files';
