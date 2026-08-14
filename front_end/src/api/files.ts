/** File helpers shared by the drop zone and the upload cards. */

import { UPLOAD_LIMITS } from './config';

export interface RejectedFile {
  name: string;
  reason: string;
}

export function extensionOf(name: string): string {
  const i = name.lastIndexOf('.');
  return i === -1 ? '' : name.slice(i + 1).toLowerCase();
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ${units[unit]}`;
}

/**
 * Split a drop / picker selection into what we'll send and what we won't.
 *
 * @param alreadySelected files already staged from an earlier drop. The server
 *   rejects the whole job past `maxFiles`, so the overflow is turned away here
 *   with a reason the user can see instead of failing the upload later.
 */
export function partitionFiles(
  files: File[],
  alreadySelected = 0,
): {
  accepted: File[];
  rejected: RejectedFile[];
} {
  const accepted: File[] = [];
  const rejected: RejectedFile[] = [];
  let slots = Math.max(0, UPLOAD_LIMITS.maxFiles - alreadySelected);

  for (const file of files) {
    const ext = extensionOf(file.name);
    if (!UPLOAD_LIMITS.acceptedExtensions.includes(ext)) {
      rejected.push({ name: file.name, reason: `.${ext || '?'} is not supported` });
    } else if (file.size > UPLOAD_LIMITS.maxFileBytes) {
      rejected.push({
        name: file.name,
        reason: `larger than ${formatBytes(UPLOAD_LIMITS.maxFileBytes)}`,
      });
    } else if (slots === 0) {
      rejected.push({
        name: file.name,
        reason: `over the ${UPLOAD_LIMITS.maxFiles}-file limit`,
      });
    } else {
      accepted.push(file);
      slots--;
    }
  }

  return { accepted, rejected };
}

/** Short uppercase badge shown on the file card ("PDF", "PNG", …). */
export function fileBadge(name: string): string {
  return (extensionOf(name) || 'FILE').slice(0, 4).toUpperCase();
}

/** Colour used for the file-type badge. */
export function fileBadgeColor(name: string): string {
  const ext = extensionOf(name);
  if (ext === 'pdf') return '#ef4444';
  if (['png', 'jpg', 'jpeg', 'heic', 'tif', 'tiff'].includes(ext)) return '#6366f1';
  return '#64748b';
}
