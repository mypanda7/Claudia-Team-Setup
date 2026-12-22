export interface Device { id: string; key: CryptoKey; banner?: 'new' }

const open = () =>
  new Promise<IDBDatabase>((done, fail) => {
    const req = indexedDB.open('team-hub', 1);
    req.onupgradeneeded = () => req.result.createObjectStore('device');
    req.onsuccess = () => done(req.result);
    req.onerror = () => fail(req.error);
  });
const run = async <T>(mode: IDBTransactionMode, use: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> => {
  try {
    const db = await open();
    return await new Promise<T>((done, fail) => {
      const req = use(db.transaction('device', mode).objectStore('device'));
      req.onsuccess = () => (db.close(), done(req.result));
      req.onerror = () => (db.close(), fail(req.error));
    });
  } catch {
    return undefined;
  }
};

export const getDevice = () => run<Device | undefined>('readonly', (s) => s.get('me'));
export const putDevice = (d: Device) => run('readwrite', (s) => s.put(d, 'me'));
export async function clearBanner() {
  const d = await getDevice();
  if (d?.banner) await putDevice({ id: d.id, key: d.key });
}
