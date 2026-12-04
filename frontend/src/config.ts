export const API_MODE: 'mock' | 'live' = __API_MODE__;
export const IS_MOCK = __API_MODE__ === 'mock';

export const APP_NAME: string = __APP_NAME__;
/** "OneLittleStep" → "One Little Step" */
export const APP_DISPLAY_NAME = APP_NAME.replace(/([a-zçğıöşü0-9])([A-ZÇĞİÖŞÜ])/g, '$1 $2');

export const API_BASE = '/api/v1';
export const MAX_PHOTO_BYTES = 5 * 1024 * 1024;
export const PHOTO_ACCEPT = 'image/jpeg,image/png,image/webp';
