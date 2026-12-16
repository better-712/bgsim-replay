import { useStore } from '../store';

const KEY = 'bgsim.viewer.combatScale';

export const savedCombatScale = (): number => Math.max(1, Number(localStorage.getItem(KEY)) || 1);
export const saveCombatScale = (v: number): void => localStorage.setItem(KEY, String(v));

/** Slow-down factor of the combat replay: the viewer's setting while a recording is open, 1 in normal play. */
export const combatScale = (): number => (useStore.getState().mode === 'viewer' ? savedCombatScale() : 1);
