import { createHash } from 'node:crypto';
import { businessDay } from './daily-store.mjs';

export const stableJson = value => JSON.stringify(value, (_key, item) => item && typeof item === 'object' && !Array.isArray(item)
  ? Object.fromEntries(Object.entries(item).sort(([a], [b]) => a.localeCompare(b))) : item);
export const contentHash = value => createHash('sha256').update(stableJson(value)).digest('hex');
export const contentId = (kind, value) => kind + '_' + contentHash(value).slice(0, 32);

export function materialIdentity(message, timezone = 'Asia/Shanghai') {
  const native = message.source_item_id || message.url || message.id;
  const period = message.kind === 'article' ? null : businessDay(message.observed_at ?? message.fetched_at, timezone);
  return contentId(message.kind === 'article' ? 'a' : 'o', [message.source_id, message.kind, native, period]);
}
